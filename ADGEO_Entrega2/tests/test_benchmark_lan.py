import asyncio
import json
import sys
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from adgeo.proto import cluster_pb2 as pb
from scripts import benchmark


@pytest.fixture
def lan(tmp_path, monkeypatch):
    peers = [{'id': 4, 'address': '192.168.1.10:50051'},
             {'id': 9, 'address': '192.168.1.11:50052'}]
    path = tmp_path/'cluster.lan.json'
    path.write_text(json.dumps({'peers': peers}), encoding='utf-8')
    monkeypatch.setattr(benchmark, 'Cluster', Mock(side_effect=AssertionError('Cluster local indevido')))
    monkeypatch.setattr(benchmark, 'wait_ready', AsyncMock(return_value=9))
    client = AsyncMock()
    monkeypatch.setattr(benchmark, 'Client', Mock(return_value=client))
    # O backend demo devolve a primeira banda, que gerou o gabarito sintético.
    async def result(job_id, timeout):
        request = client.submit.await_args.args[0]
        assert request.job_id == job_id
        workers = {'4': 6, '9': 6}
        return pb.JobRecord(request=request, mask_npy=request.truth_npy,
                            metrics_json=json.dumps(dict(tiles=12, workers=workers, coordinator=9)))
    client.wait.side_effect = result
    return path, client


def test_lan_uses_configured_peers_and_new_job_ids_each_run(tmp_path, lan):
    config, client = lan
    output = tmp_path/'result'
    for _ in range(2):
        summary = asyncio.run(benchmark.run(output, repetitions=2, config=config))
        assert json.loads((output/'benchmark.json').read_text()) == summary
        assert summary['mode'] == 'lan'
        assert summary['configured_peers'] == json.loads(config.read_text())['peers']
        assert summary['initial_leader'] == 9 and summary['peers'] == 2
        assert summary['threads_per_process'] is None
        for sample in summary['samples']:
            assert sample['workers'] == {'4': 6, '9': 6}
            assert sample['all_peers_used'] and sample['masks_equal']
            assert sample['coordinator'] == 9
    assert {call.args[2] for call in benchmark.wait_ready.await_args_list} == {'demo-v1'}
    ids = [call.args[0].job_id for call in client.submit.await_args_list]
    assert len(ids) == len(set(ids)) == 6
    assert client.close.await_count == 2
    assert not (output/'cluster').exists()


def test_lan_refuses_invalid_cluster_before_submitting(tmp_path, lan):
    config, client = lan
    benchmark.wait_ready.side_effect = ValueError('Modelos diferentes')
    with pytest.raises(ValueError, match='Modelos diferentes'):
        asyncio.run(benchmark.run(tmp_path, config=config))
    client.submit.assert_not_awaited()
    client.close.assert_awaited_once()
    assert not (tmp_path/'benchmark.json').exists()


def test_lan_synthetic_weights_require_shared_files(tmp_path, lan):
    config, client = lan
    with pytest.raises(ValueError, match='--prepare-synthetic-weights'):
        asyncio.run(benchmark.run(tmp_path, backend='unet', synthetic_weights=True, config=config))
    client.submit.assert_not_awaited()
    assert not (tmp_path/'models_artificiais').exists()


def test_lan_uses_existing_synthetic_files_and_checks_model_id(tmp_path, lan, monkeypatch):
    config, client = lan
    monkeypatch.setitem(sys.modules, 'torch', Mock())
    predictor = benchmark.DemoPredictor()
    predictor.model_id = 'unet-shared'
    block = SimpleNamespace(bloco=[SimpleNamespace(out_channels=2)])
    predictor.model = SimpleNamespace(encoder=[block]*4, bottleneck=block)
    monkeypatch.setattr(benchmark, 'TorchPredictor', Mock(return_value=predictor))
    monkeypatch.setattr(benchmark, 'prepare_synthetic_weights', Mock(side_effect=AssertionError))
    summary = asyncio.run(benchmark.run(tmp_path, repetitions=2, backend='unet',
        checkpoint='shared.pth', normalization='shared.npz', synthetic_weights=True, config=config))
    benchmark.TorchPredictor.assert_called_once_with('shared.pth', 'shared.npz')
    assert benchmark.wait_ready.await_args.args[2] == 'unet-shared'
    assert summary['artificial_weights'] and summary['channels'] == [2]*5
    assert all(call.args[0].model_id == 'unet-shared' for call in client.submit.await_args_list)


@pytest.mark.parametrize('existing', ['unet.pth', 'normalizacao.npz'])
def test_preparation_does_not_replace_any_existing_file(tmp_path, existing):
    path = tmp_path/existing
    path.write_bytes(b'original')
    with pytest.raises(FileExistsError):
        benchmark.prepare_synthetic_weights(tmp_path)
    assert list(tmp_path.iterdir()) == [path]
    assert path.read_bytes() == b'original'
