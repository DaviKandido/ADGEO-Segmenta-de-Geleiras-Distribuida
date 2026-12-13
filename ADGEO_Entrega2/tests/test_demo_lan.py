import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from adgeo.proto import cluster_pb2 as pb
from scripts import demo


def test_normal_demo_with_two_existing_peers(tmp_path, monkeypatch):
    async def run():
        cluster = demo.Cluster(tmp_path/'existing', count=2, delay=0)
        try:
            cluster.start_all()
            config = cluster.config_path
            original = config.read_bytes()
            monkeypatch.setattr(demo, 'Cluster', lambda *a, **kw: pytest.fail('Criou processos locais'))
            for folder in ('first', 'second'):
                await demo.run(tmp_path/folder, config=config)
                summary = json.loads((tmp_path/folder/'summary.json').read_text())
                assert len(summary) == 1 and summary[0]['scenario'] == 'none'
                result = summary[0]
                assert result['mask_equals_local'] and result['mode'] == 'lan'
                assert result['initial_leader'] == result['final_coordinator'] == 2
                assert set(result['metrics']['workers']) == {'1', '2'}
                assert result['nodes'] == 2 and result['stopped_node'] is None
                assert all(proc.poll() is None for proc in cluster.processes.values())
                if folder == 'first':
                    previous = result['job_id']
                else:
                    assert previous != result['job_id']
            assert config.read_bytes() == original
        finally:
            cluster.close()
    asyncio.run(run())


def test_manual_failure_requires_interruption_during_processing(capsys):
    peer = pb.Status(node_id=5, tiles_computed=99)
    client = SimpleNamespace(wait=AsyncMock(return_value=pb.JobRecord(state='done')),
                             statuses=AsyncMock(return_value={5: peer}))
    with pytest.raises(RuntimeError, match='terminou antes'):
        asyncio.run(demo.manual_failure(client, {}, 5, 99, 'job'))
    assert 'Ctrl+C' not in capsys.readouterr().err
