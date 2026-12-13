"""Entrega 1: RPC real, costura e eleição, sem replicação de jobs."""
import argparse
import asyncio
from contextlib import AsyncExitStack
import json
from pathlib import Path
import sys
import time
import uuid
import grpc
import numpy as np
from adgeo.client import Client
from adgeo.cli import save_result
from adgeo.dataset import synthetic_scene
from adgeo.node import read_config
from adgeo.proto import cluster_pb2 as pb
from adgeo.tiles import encode, decode
from .cluster_support import Cluster, stable_leader
from .lan import wait_ready, wait_stopped


async def run_demo(directory, config=None, scenario=None):
    """Sem configuração, controla três processos locais. Na LAN só atua como cliente."""
    if scenario is None:
        scenario = 'none' if config is not None else 'leader'
    if scenario not in ('none', 'leader'):
        raise ValueError('Cenário inválido. Use none ou leader.')
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    image, truth = synthetic_scene(577, 641)
    expected = (image[0] >= .5).astype(np.uint8)
    expected[truth == 255] = 255
    # Um nó externo pode manter jobs e tiles de uma demonstração anterior.
    suffix = '-' + uuid.uuid4().hex if config is not None else ''

    async def job(job_id, output, leader):
        request = pb.JobRequest(job_id=job_id, image_npy=encode(image),
            truth_npy=encode(truth), tile_size=128, overlap=32, model_id='demo-v1')
        start = time.monotonic()
        await client.submit(request)
        result = await client.wait(job_id)
        if not np.array_equal(decode(result.mask_npy), expected):
            raise RuntimeError('A máscara distribuída divergiu da referência local.')
        metrics = json.loads(result.metrics_json)
        if metrics['coordinator'] != leader:
            raise RuntimeError(f'O job deveria ter sido coordenado pelo nó {leader}.')
        save_result(result, directory/output)
        return dict(job_id=job_id, metrics=metrics,
                    total_seconds=time.monotonic()-start, mask_equals_local=True)

    async with AsyncExitStack() as resources:
        if config is None:
            cluster = Cluster(directory/'peers', delay=.04)
            resources.callback(cluster.close)
            cluster.start_all()
            cfg = cluster.cfg
        else:
            cfg = read_config(config)
        client = Client(cfg)
        resources.push_async_callback(client.close)
        if config is None:
            leader = 3
            await stable_leader(client, leader, [1, 2, 3])
        else:
            leader = await wait_ready(client, cfg, 'demo-v1')
        normal = await job('entrega1-normal' + suffix, 'normal', leader)
        summary = dict(stage=1, scenario=scenario, initial_leader=leader, final_leader=leader,
                       normal=normal, synthetic_data=True)
        if config is not None:
            summary.update(mode='lan', config=cfg)

        if scenario == 'leader':
            if config is None:
                cluster.stop(leader)
                start = time.monotonic()
                successor = 2
                await stable_leader(client, successor, [1, 2])
                summary['election_seconds'] = time.monotonic()-start
            else:
                print(f'Primeiro job concluído. Agora pressione Ctrl+C no terminal do nó '
                      f'{leader} e deixe os demais ligados. Aguardando até 120 s pela '
                      'nova eleição.', file=sys.stderr, flush=True)
                # O intervalo de espera inclui a ação manual e não mede a eleição.
                successor = await wait_stopped(client, cfg, leader, timeout=120)
            try:
                await client.stubs[successor].GetJob(pb.JobKey(job_id=normal['job_id']), timeout=2)
            except grpc.RpcError as error:
                if error.code() != grpc.StatusCode.NOT_FOUND:
                    raise
            else:
                raise RuntimeError('Entrega 1 não deveria replicar o estado do job.')
            after = await job('entrega1-novo-job' + suffix, 'after_election', successor)
            summary.update(final_leader=successor, previous_job_replicated=False,
                           after_election=after)
        summary['passed'] = True
        (directory/'summary.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
        return summary


def main():
    parser = argparse.ArgumentParser(description='Demonstração de inferência e eleição da Entrega 1.')
    parser.add_argument('--config', help='JSON dos nós já iniciados com o backend demo.')
    parser.add_argument('--scenario', choices=['none', 'leader'],
                        help='Sem falha (padrão com --config) ou queda do líder (padrão local).')
    parser.add_argument('--output', help='Pasta de resultados da demonstração.')
    args = parser.parse_args()
    output = args.output or ('output/lan/demo' if args.config is not None else 'output/tests/demo')
    try:
        print(json.dumps(asyncio.run(run_demo(output, args.config, args.scenario)), indent=2))
    except (OSError, ValueError, RuntimeError) as error:
        parser.error(str(error))


if __name__ == '__main__':
    main()
