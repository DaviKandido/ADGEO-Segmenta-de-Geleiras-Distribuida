"""Compara o mesmo pipeline local e distribuído, sem pressupor speedup."""
import argparse
import asyncio
from contextlib import AsyncExitStack
import json
import os
from pathlib import Path
import statistics
from tempfile import TemporaryDirectory
import time
import uuid
import numpy as np
from adgeo.client import Client
from adgeo.dataset import synthetic_scene
from adgeo.node import read_config
from adgeo.predictor import DemoPredictor, TorchPredictor
from adgeo.proto import cluster_pb2 as pb
from adgeo.tiles import encode, decode, split, Stitcher
from scripts.demo import Cluster, stable_leader
from scripts.lan import wait_ready


def prepare_synthetic_weights(directory):
    """Gera um par para copiar aos peers. O ID do modelo usa os bytes dos arquivos."""
    directory = Path(directory)
    checkpoint, normalization = directory/'unet.pth', directory/'normalizacao.npz'
    if checkpoint.exists() or normalization.exists():
        raise FileExistsError(f'Já há pesos ou normalização em {directory}. Escolha outra pasta.')
    import torch
    from adgeo.unet import UNet
    directory.mkdir(parents=True, exist_ok=True)
    torch.manual_seed(42)
    model = UNet(13).eval()
    with checkpoint.open('xb') as weights:
        torch.save({'modelo': model.state_dict()}, weights)
    with normalization.open('xb') as norm:
        np.savez(norm, media=np.zeros(13, np.float32), desvio=np.ones(13, np.float32))
    return checkpoint, normalization


async def run(directory, repetitions=3, backend='demo', checkpoint=None, normalization=None,
              synthetic_weights=False, config=None):
    if repetitions < 2:
        raise ValueError('Use pelo menos duas repetições.')
    external = config is not None
    if backend == 'demo' and (synthetic_weights or checkpoint or normalization):
        raise ValueError('Pesos e normalização exigem --backend unet.')
    if backend == 'unet':
        if synthetic_weights and not external:
            if checkpoint or normalization:
                raise ValueError('Escolha arquivos fornecidos ou pesos artificiais.')
        elif not checkpoint or not normalization:
            raise ValueError('Informe --checkpoint e --normalization iguais aos dos nós. '
                             'Para pesos artificiais na rede, use --prepare-synthetic-weights PASTA '
                             'uma vez e copie os dois arquivos para cada PC.')
    cfg = read_config(config) if external else None
    directory = Path(directory).resolve()
    directory.mkdir(parents=True, exist_ok=True)
    os.environ['OMP_NUM_THREADS'] = '1'
    os.environ['MKL_NUM_THREADS'] = '1'
    async with AsyncExitStack() as stack:
        extra = []
        channels = None
        if backend == 'unet':
            import torch
            torch.set_num_threads(1)
            if synthetic_weights and not external:
                model_dir = directory/'models_artificiais'
                if model_dir.exists():
                    # Em uma nova medição local, deixe intactos os pesos já exportados.
                    model_dir = stack.enter_context(TemporaryDirectory(dir=directory))
                checkpoint, normalization = prepare_synthetic_weights(model_dir)
            predictor = TorchPredictor(checkpoint, normalization)
            blocks = [*predictor.model.encoder, predictor.model.bottleneck]
            channels = [block.bloco[0].out_channels for block in blocks]
            extra = ['--backend', 'unet', '--checkpoint', str(Path(checkpoint).resolve()),
                     '--normalization', str(Path(normalization).resolve())]
        else:
            predictor = DemoPredictor()
        if not external:
            cluster = Cluster(directory/'cluster', delay=0, extra=extra)
            stack.callback(cluster.close)
            cluster.start_all()
            cfg = cluster.cfg
        client = Client(cfg)
        stack.push_async_callback(client.close)
        if external:
            leader = await wait_ready(client, cfg, predictor.model_id, timeout=60)
        else:
            leader = 3
            await stable_leader(client, leader, [1, 2, 3], timeout=60)

        image, truth = synthetic_scene(255, 321)
        valid = truth != 255

        def local():
            stitcher = Stitcher(valid.shape)
            for patch in split(image, 128, 32, valid):
                stitcher.add(patch, predictor(patch.image, patch.valid))
            return stitcher.finish(valid)

        async def distributed(job_id):
            request = pb.JobRequest(job_id=job_id, image_npy=encode(image),
                truth_npy=encode(truth), tile_size=128, overlap=32,
                model_id=predictor.model_id)
            await client.submit(request)
            return await client.wait(job_id, timeout=120)
        # Jobs concluídos e tiles ficam em disco nos peers que continuam em execução.
        prefix = 'benchmark-' + uuid.uuid4().hex
        local()
        await distributed(f'{prefix}-warmup')
        samples = []
        configured = {str(p['id']) for p in cfg['peers']}
        for i in range(repetitions):
            job_id = f'{prefix}-run-{i}'
            start = time.perf_counter()
            expected = local()
            sequential = time.perf_counter()-start
            start = time.perf_counter()
            result = await distributed(job_id)
            parallel = time.perf_counter()-start
            if not np.array_equal(expected, decode(result.mask_npy)):
                raise RuntimeError(f'A máscara do job {job_id} difere da referência local.')
            stats = json.loads(result.metrics_json)
            workers = stats['workers']
            if not workers or not set(workers) <= configured or sum(workers.values()) != stats['tiles']:
                raise RuntimeError(f'Contagem de tiles ou IDs dos workers incompatíveis em {job_id}.')
            samples.append(dict(repetition=i+1, job_id=job_id, local_seconds=sequential,
                distributed_seconds=parallel, speedup=sequential/parallel,
                masks_equal=True, workers=workers, all_peers_used=set(workers) == configured,
                coordinator=stats['coordinator'], tiles=stats['tiles']))
        seq = statistics.median(s['local_seconds'] for s in samples)
        dist = statistics.median(s['distributed_seconds'] for s in samples)
        summary = dict(backend=backend, artificial_weights=synthetic_weights,
            mode='lan' if external else 'local', configured_peers=cfg['peers'], initial_leader=leader,
            synthetic_images=True, channels=channels, warmup_job_id=f'{prefix}-warmup',
            shape=list(image.shape), tile_size=128, overlap=32, tiles=samples[0]['tiles'],
            peers=len(configured), threads_per_process=None if external else 1,
            repetitions=repetitions, startup_excluded=True,
            caches_reused_between_repetitions=False, local_median_seconds=seq,
            distributed_median_seconds=dist, speedup=seq/dist, samples=samples,
            model_id=predictor.model_id,
            interpretation=('Imagem sintética. Confira os tiles por worker em cada amostra. '
                            'Os endereços não comprovam quantas máquinas físicas participaram.'
                            if external else
                            'CPU local e imagens sintéticas. Não mede qualidade de segmentação nem desempenho entre máquinas físicas.'))
        (directory/'benchmark.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
        return summary


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output')
    parser.add_argument('--config', help='JSON dos nós já iniciados. Sem essa opção, inicia três nós locais.')
    parser.add_argument('--repetitions', type=int, default=3)
    parser.add_argument('--backend', choices=['demo', 'unet'], default='demo')
    parser.add_argument('--checkpoint')
    parser.add_argument('--normalization')
    parser.add_argument('--synthetic-weights', action='store_true',
                        help='Gera pesos locais. Com --config, identifica os arquivos fornecidos como artificiais.')
    parser.add_argument('--prepare-synthetic-weights', metavar='PASTA',
                        help='Somente gera unet.pth e normalizacao.npz para copiar a todos os PCs.')
    args = parser.parse_args()
    try:
        if args.prepare_synthetic_weights is not None:
            if args.config or args.checkpoint or args.normalization or args.synthetic_weights:
                parser.error('Use --prepare-synthetic-weights PASTA separadamente do benchmark.')
            weights, norm = prepare_synthetic_weights(args.prepare_synthetic_weights)
            print(f'Copie {weights} e {norm} para todos os nós e use esses arquivos no cliente.')
            return
        output = args.output or ('output/lan/benchmark' if args.config else 'output/tests/benchmark')
        print(json.dumps(asyncio.run(run(output, args.repetitions, args.backend,
            args.checkpoint, args.normalization, args.synthetic_weights, args.config)), indent=2))
    except (OSError, ValueError, RuntimeError) as error:
        parser.error(str(error))


if __name__ == '__main__':
    main()
