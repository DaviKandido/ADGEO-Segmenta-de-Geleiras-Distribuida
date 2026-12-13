"""Demonstração com três processos locais ou peers já iniciados na rede."""
import argparse
import asyncio
from contextlib import AsyncExitStack
import json
import os
from pathlib import Path
import socket
import shutil
import subprocess
import sys
import time
import uuid
import numpy as np
from adgeo.client import Client
from adgeo.cli import save_result
from adgeo.dataset import synthetic_scene
from adgeo.node import read_config
from adgeo.proto import cluster_pb2 as pb
from adgeo.tiles import encode, decode
from scripts.lan import wait_ready, wait_stopped

ROOT = Path(__file__).resolve().parents[1]


class Cluster:
    def __init__(self, directory, count=3, delay=.06, extra=None):
        self.directory = Path(directory).resolve()
        self.directory.mkdir(parents=True, exist_ok=True)
        self.state_directory = self.directory/('_state_'+uuid.uuid4().hex)
        self.state_directory.mkdir()
        self._created_state_directory = self.state_directory.resolve()
        # Reserva portas até obter todas, evitando repetição dentro da seleção.
        sockets = []
        for _ in range(count):
            s = socket.socket()
            s.bind(('127.0.0.1', 0))
            sockets.append(s)
        self.cfg = dict(peers=[dict(id=i+1, address=f'127.0.0.1:{s.getsockname()[1]}')
                               for i, s in enumerate(sockets)],
                        heartbeat_interval=.15, heartbeat_timeout=.25,
                        failure_timeout=.9, election_timeout=2.5, tile_timeout=8)
        for s in sockets:
            s.close()
        self.config_path = self.directory/'cluster.json'
        self.config_path.write_text(json.dumps(self.cfg, indent=2), encoding='utf-8')
        self.processes = {}
        self.files = []
        self.delay = delay
        self.extra = extra or []

    def start(self, node):
        log = (self.directory/f'node-{node}.log').open(
            'a' if node in self.processes else 'w', encoding='utf-8')
        self.files.append(log)
        flags = subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0
        self.processes[node] = subprocess.Popen([
            sys.executable, '-m', 'adgeo', 'node', '--id', str(node),
            '--config', str(self.config_path), '--data-dir', str(self.state_directory/f'node-{node}'),
            '--demo-delay', str(self.delay), *self.extra], cwd=ROOT,
            stdout=log, stderr=subprocess.STDOUT, creationflags=flags)

    def start_all(self):
        for p in self.cfg['peers']:
            self.start(p['id'])

    def stop(self, node):
        p = self.processes[node]
        if p.poll() is None:
            p.kill()
            p.wait(timeout=10)

    def close(self):
        for node in self.processes:
            self.stop(node)
        for file in self.files:
            file.close()
        # Só remove o diretório temporário criado por esta instância. Os logs,
        # resultados e demais arquivos escolhidos pelo usuário são preservados.
        target = self.state_directory.resolve()
        if (target != self._created_state_directory or target.parent != self.directory
                or not target.name.startswith('_state_')):
            raise RuntimeError('Diretório temporário fora da área esperada.')
        # Só aplica o namespace de caminhos longos depois de validar o alvo.
        # Sem ele, rmtree pode localizar a pasta e falhar nos hashes dos arquivos
        # filhos ao ultrapassarem MAX_PATH no Windows.
        if os.name == 'nt':
            prefix = os.sep * 2 + '?' + os.sep
            raw = str(target)
            if not raw.startswith(prefix):
                if raw.startswith(os.sep * 2):
                    raw = 'UNC' + raw[1:]
                target = Path(prefix + raw)
        for attempt in range(6):
            try:
                if target.exists():
                    shutil.rmtree(target)
                break
            except PermissionError:
                # No Windows, o antivírus pode manter o arquivo recém-gravado
                # aberto por um instante após o término de todos os processos.
                if attempt == 5:
                    print(f'Estado temporário preservado por bloqueio do Windows: {target}', file=sys.stderr)
                else:
                    time.sleep(.2)


async def stable_leader(client, expected, alive, timeout=20):
    end = time.monotonic()+timeout
    while time.monotonic() < end:
        states = await client.statuses()
        if all(states[i] and states[i].leader_id == expected for i in alive):
            return
        await asyncio.sleep(.1)
    raise AssertionError(f'Não convergiu para líder {expected}.')


async def manual_failure(client, cfg, target, baseline, job_id):
    """A parada é feita no PC indicado. O cliente apenas observa os heartbeats."""
    result = asyncio.create_task(client.wait(job_id, timeout=180))
    prompted = False
    try:
        async with asyncio.timeout(120):
            while True:
                status = (await client.statuses()).get(target)
                if result.done():
                    await result
                    raise RuntimeError('O job terminou antes de confirmar a parada. '
                                       'Reinicie os nós com --demo-delay 1 e repita.')
                if not prompted:
                    if status is None:
                        raise RuntimeError(f'O nó {target} ficou indisponível antes do teste.')
                    if status.tiles_computed > baseline:
                        print(f'Agora pressione Ctrl+C no terminal do nó {target}. '
                              'Deixe os demais nós ligados.', file=sys.stderr, flush=True)
                        prompted = True
                elif status is None:
                    break
                await asyncio.sleep(.1)
            successor = await wait_stopped(client, cfg, target)
        return await result, successor
    finally:
        result.cancel()
        await asyncio.gather(result, return_exceptions=True)


async def scenario(directory, failure='none', config=None):
    if failure not in ('none', 'leader', 'worker'):
        raise ValueError('Cenário inválido.')
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    external = config is not None
    async with AsyncExitStack() as resources:
        if external:
            cfg = read_config(config)
        else:
            cluster = Cluster(directory)
            resources.callback(cluster.close)
            cluster.start_all()
            cfg = cluster.cfg
        client = Client(cfg)
        resources.push_async_callback(client.close)
        ids = sorted(p['id'] for p in cfg['peers'])
        leader = max(ids)
        if external:
            leader = await wait_ready(client, cfg, 'demo-v1')
        else:
            await stable_leader(client, leader, ids)
        image, truth = synthetic_scene(577, 641)
        job_id = 'teste-'+failure + ('-'+uuid.uuid4().hex if external else '')
        request = pb.JobRequest(job_id=job_id, image_npy=encode(image),
                                truth_npy=encode(truth), tile_size=128,
                                overlap=32, model_id='demo-v1', pixel_area_m2=100)
        expected_leader = leader
        target = None
        if failure != 'none':
            target = leader if failure == 'leader' else ids[0]
            if external:
                state = (await client.statuses()).get(target)
                if state is None:
                    raise RuntimeError(f'Nó {target} indisponível antes da submissão.')
                baseline = state.tiles_computed
                print(f'Prepare o terminal do nó {target} e aguarde o aviso de parada.',
                      file=sys.stderr, flush=True)
        started = time.monotonic()
        await client.submit(request)
        election_seconds = None
        if external and target is not None:
            result, expected_leader = await manual_failure(client, cfg, target, baseline, job_id)
        elif target is not None:
            # Espera evidência de computação para interromper um job em execução.
            for _ in range(100):
                states = await client.statuses()
                if sum(s.tiles_computed for s in states.values() if s) >= 3:
                    break
                await asyncio.sleep(.03)
            else:
                raise RuntimeError('Nenhuma evidência de processamento antes da parada.')
            cluster.stop(target)
            if failure == 'leader':
                election_started = time.monotonic()
                expected_leader = ids[-2]
                await stable_leader(client, expected_leader, ids[:-1])
                election_seconds = time.monotonic()-election_started
            result = await client.wait(job_id, timeout=60)
        else:
            result = await client.wait(job_id, timeout=120)
        elapsed = time.monotonic()-started
        mask = decode(result.mask_npy)
        expected = (image[0] >= .5).astype(np.uint8)
        expected[truth == 255] = 255
        if not np.array_equal(mask, expected):
            raise RuntimeError('Máscara difere da referência local.')
        stats = json.loads(result.metrics_json)
        if stats['iou'] != 1 or stats['dice'] != 1:
            raise RuntimeError('Métricas diferentes do esperado para a cena sintética.')
        if stats['coordinator'] != expected_leader or result.request.job_id != job_id:
            raise RuntimeError('O resultado não confirma a execução do job pelo líder esperado.')
        save_result(result, directory/'result')
        evidence = dict(scenario=failure, passed=True, nodes=len(ids), job_id=job_id,
                        mode='lan' if external else 'local', configured_peers=cfg['peers'],
                        initial_leader=leader, stopped_node=target,
                        input_shape=list(image.shape), tiles=stats['tiles'],
                        mask_equals_local=True, synthetic=True,
                        final_coordinator=stats['coordinator'],
                        total_seconds=elapsed,
                        reelection_seconds=election_seconds, metrics=stats)
        (directory/'evidence.json').write_text(json.dumps(evidence, indent=2), encoding='utf-8')
        return evidence


async def run(output, config=None, selected=None):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    all_results = []
    scenarios = ('none',) if config is not None else ('none', 'worker', 'leader')
    if selected is not None:
        scenarios = (selected,)
    for failure in scenarios:
        result = await scenario(output/failure, failure, config=config)
        all_results.append(result)
        print(json.dumps({k:v for k,v in result.items() if k != 'metrics'}), flush=True)
    (output/'summary.json').write_text(json.dumps(all_results, indent=2), encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description='Demonstração de inferência e recuperação da Entrega 2.')
    parser.add_argument('--config', help='JSON dos nós já iniciados com o backend demo.')
    parser.add_argument('--scenario', choices=['none', 'worker', 'leader'],
                        help='Na LAN, o padrão é none. Para falhas use nós com --demo-delay 1.')
    parser.add_argument('--output', help='Pasta de resultados da demonstração.')
    args = parser.parse_args()
    output = args.output or ('output/lan/demo' if args.config is not None else 'output/tests/demo')
    try:
        asyncio.run(run(output, args.config, args.scenario))
    except (OSError, ValueError, RuntimeError) as error:
        parser.error(str(error) or 'Tempo esgotado aguardando a parada e a eleição.')


if __name__ == '__main__':
    main()
