"""Configuração e verificação de peers iniciados pelos operadores da rede local."""
import argparse
import asyncio
from ipaddress import IPv4Address
import json
from pathlib import Path
import time


def lan_config(addresses):
    ips = [IPv4Address(address) for address in addresses]
    if not 2 <= len(ips) <= 65535 - 50050 or len(set(ips)) != len(ips):
        raise ValueError('Informe pelo menos dois IPv4 distintos, um por PC.')
    if any(ip.is_loopback or ip.is_unspecified or ip.is_multicast or ip.is_reserved for ip in ips):
        raise ValueError('Use o IPv4 da interface de rede de cada PC.')
    peers = [{'id': i, 'address': f'{ip}:{50050+i}'} for i, ip in enumerate(ips, 1)]
    return dict(peers=peers, heartbeat_interval=.3, heartbeat_timeout=.8,
                failure_timeout=3, election_timeout=5, tile_timeout=30)


async def _wait_cluster(client, cfg, model_id, timeout, stopped=None):
    peers = {p['id']: p['address'] for p in cfg['peers']}
    if len(peers) < 2:
        raise ValueError('Configure pelo menos dois nós para o teste de rede.')
    if stopped is not None and stopped not in peers:
        raise ValueError(f'Nó {stopped} ausente da configuração.')
    alive = sorted(set(peers) - {stopped})
    leader = max(alive)
    end = time.monotonic() + timeout
    previous = None
    reason = 'aguardando respostas'
    while time.monotonic() < end:
        states = await client.statuses()
        missing = [f'{i} ({peers[i]})' for i in alive if states.get(i) is None]
        rounds = set()
        for i in alive:
            state = states.get(i)
            if state is None:
                continue
            if state.node_id != i:
                raise ValueError(f'{peers[i]} respondeu como nó {state.node_id}, esperado {i}. '
                                 'Confira os IDs e o JSON em todos os PCs.')
            if state.model_id != model_id:
                raise ValueError(f'Modelo diferente no nó {i} ({peers[i]}). '
                                 'Confira o backend, os pesos e a normalização.')
            rounds.add((state.round.counter, state.round.initiator))
        if missing:
            reason = 'sem resposta de ' + ', '.join(missing) + '. Confira IPs, portas TCP e firewall'
        elif stopped is not None and states.get(stopped) is not None:
            reason = f'o nó {stopped} ainda responde'
        elif len(rounds) != 1 or any(states[i].leader_id != leader for i in alive):
            reason = f'os nós ainda não concordam na rodada e no líder {leader}'
        else:
            # Exigir duas amostras evita medir durante a circulação do anúncio de líder.
            if previous == rounds:
                return leader
            previous = rounds
            await asyncio.sleep(.2)
            continue
        previous = None
        await asyncio.sleep(.2)
    raise TimeoutError(f'Cluster indisponível após {timeout:g} s, {reason}.')


async def wait_ready(client, cfg, model_id, timeout=30):
    return await _wait_cluster(client, cfg, model_id, timeout)


async def wait_stopped(client, cfg, target, timeout=120):
    return await _wait_cluster(client, cfg, 'demo-v1', timeout, stopped=target)


def main():
    parser = argparse.ArgumentParser(description='Gera config/cluster.lan.json na ordem dos IDs.')
    parser.add_argument('ips', nargs='+', metavar='IPv4', help='IPv4 de cada PC, começando pelo nó 1')
    args = parser.parse_args()
    try:
        cfg = lan_config(args.ips)
    except ValueError as exc:
        parser.error(str(exc))
    path = Path('config/cluster.lan.json')
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cfg, indent=2) + '\n', encoding='utf-8')
    print(f'Copie {path} para os demais PCs.')
    for peer in cfg['peers']:
        print(f"Nó {peer['id']} em {peer['address']}")


if __name__ == '__main__':
    main()
