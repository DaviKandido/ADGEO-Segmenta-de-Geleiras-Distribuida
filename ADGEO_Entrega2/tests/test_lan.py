import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from adgeo.proto import cluster_pb2 as pb
from scripts.lan import lan_config, wait_ready, wait_stopped


def test_two_or_three_pcs():
    ips = ['192.168.1.25', '192.168.1.24', '192.168.1.26']
    cfg = lan_config(ips)
    assert cfg['peers'] == [
        {'id': 1, 'address': '192.168.1.25:50051'},
        {'id': 2, 'address': '192.168.1.24:50052'},
        {'id': 3, 'address': '192.168.1.26:50053'}]
    assert lan_config(ips[:2])['peers'] == cfg['peers'][:2]
    for invalid in ['127.0.0.1', '0.0.0.0', '192.168.1.256', ips[0]]:
        with pytest.raises(ValueError):
            lan_config([ips[0], invalid])
    with pytest.raises(ValueError):
        lan_config(ips[:1])


def state(node, leader=2, term=4, model='demo-v1'):
    return pb.Status(node_id=node, leader_id=leader, model_id=model,
                     round=pb.Round(counter=term, initiator=leader))


def test_requires_stable_leader_and_round():
    cfg = lan_config(['192.168.0.11', '192.168.0.12'])
    ready = {1: state(1), 2: state(2)}
    client = SimpleNamespace(statuses=AsyncMock(side_effect=[
        {1: state(1, term=3), 2: state(2)}, ready, ready]))
    assert asyncio.run(wait_ready(client, cfg, 'demo-v1')) == 2
    assert client.statuses.await_count == 3
    after = {1: state(1, leader=1, term=5), 2: None}
    client.statuses = AsyncMock(side_effect=[ready, after, after])
    assert asyncio.run(wait_stopped(client, cfg, 2)) == 1
    assert client.statuses.await_count == 3


def test_diagnoses_unreachable_or_wrong_peer():
    cfg = lan_config(['192.168.0.11', '192.168.0.12'])
    client = SimpleNamespace(statuses=AsyncMock())
    for status, error, match in [(None, TimeoutError, '192.168.0.12:50052'),
                                 (state(1), ValueError, 'respondeu como nó 1'),
                                 (state(2, model='unet'), ValueError, 'Modelo diferente')]:
        client.statuses.return_value = {1: state(1), 2: status}
        with pytest.raises(error, match=match):
            asyncio.run(wait_ready(client, cfg, 'demo-v1', timeout=.1))
