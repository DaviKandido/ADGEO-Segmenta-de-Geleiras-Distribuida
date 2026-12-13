"""Demonstração da Entrega 1 como cliente de processos já iniciados."""
import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import grpc
import numpy as np
import pytest
from adgeo.proto import cluster_pb2 as pb
from adgeo.tiles import encode
from scripts import demo


@pytest.fixture
def lan(tmp_path, monkeypatch):
    config = tmp_path/'cluster.lan.json'
    config.write_text(json.dumps({'peers': [
        {'id': 23, 'address': '192.168.10.23:50051'},
        {'id': 7, 'address': '192.168.10.7:50052'},
    ]}), encoding='utf-8')
    image = np.array([[[.8, .2]]], dtype=np.float32)
    truth = np.array([[1, 0]], dtype=np.uint8)
    monkeypatch.setattr(demo, 'synthetic_scene', lambda *_: (image, truth))
    monkeypatch.setattr(demo, 'Cluster', lambda *a, **kw: pytest.fail('Criou processos locais'))

    missing = grpc.aio.AioRpcError(grpc.StatusCode.NOT_FOUND, (), ())
    successor = SimpleNamespace(GetJob=AsyncMock(side_effect=missing))
    client = SimpleNamespace(submit=AsyncMock(), close=AsyncMock(), stubs={7: successor})

    def result(job_id):
        coordinator = 7 if successor.GetJob.await_count else 23
        return pb.JobRecord(request=pb.JobRequest(job_id=job_id), mask_npy=encode(truth),
                            metrics_json=json.dumps({'coordinator': coordinator}))

    client.wait = AsyncMock(side_effect=result)
    monkeypatch.setattr(demo, 'Client', lambda cfg: client)
    monkeypatch.setattr(demo, 'wait_ready', AsyncMock(return_value=23))
    monkeypatch.setattr(demo, 'wait_stopped', AsyncMock(return_value=7))
    return config, client


def test_lan_default_runs_only_normal_with_fresh_jobs(lan, tmp_path):
    config, client = lan
    original = config.read_bytes()
    first = asyncio.run(demo.run_demo(tmp_path/'one', config))
    second = asyncio.run(demo.run_demo(tmp_path/'two', config))
    assert first['scenario'] == 'none'
    assert first['initial_leader'] == first['final_leader'] == 23
    assert 'after_election' not in first and 'previous_job_replicated' not in first
    assert first['normal']['job_id'] != second['normal']['job_id']
    assert first['config']['peers'] == json.loads(original)['peers']
    assert config.read_bytes() == original
    assert client.close.await_count == client.submit.await_count == 2
    demo.wait_stopped.assert_not_awaited()


def test_lan_manual_election_uses_the_observed_successor(lan, tmp_path, capsys):
    config, client = lan
    summary = asyncio.run(demo.run_demo(tmp_path/'out', config, 'leader'))
    assert 'Ctrl+C no terminal do nó 23' in capsys.readouterr().err
    demo.wait_ready.assert_awaited_once_with(client, summary['config'], 'demo-v1')
    demo.wait_stopped.assert_awaited_once_with(client, summary['config'], 23, timeout=120)
    previous = summary['normal']['job_id']
    client.stubs[7].GetJob.assert_awaited_once_with(pb.JobKey(job_id=previous), timeout=2)
    assert summary['after_election']['job_id'] != previous
    assert summary['final_leader'] == 7
    assert summary['previous_job_replicated'] is False
    assert 'election_seconds' not in summary
    assert json.loads((tmp_path/'out'/'summary.json').read_text()) == summary


def test_lan_unobserved_failure_never_passes(lan, tmp_path):
    config, client = lan
    demo.wait_stopped.side_effect = TimeoutError('Líder ainda ativo')
    with pytest.raises(TimeoutError, match='Líder ainda ativo'):
        asyncio.run(demo.run_demo(tmp_path/'out', config, 'leader'))
    client.submit.assert_awaited_once()
    client.close.assert_awaited_once()
    assert not (tmp_path/'out'/'summary.json').exists()
