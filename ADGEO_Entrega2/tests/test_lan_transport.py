"""Consultas de andamento e leitura da configuração sem abrir portas."""
import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import grpc
import pytest
from adgeo.client import Client
from adgeo.node import Node, read_config
from adgeo.proto import cluster_pb2 as pb


@pytest.mark.parametrize('state', ['queued', 'done', 'failed'])
def test_get_job_omits_only_inputs_on_request(state):
    request = pb.JobRequest(job_id='cena', image_npy=b'imagem', truth_npy=b'gabarito',
                            tile_size=128, overlap=32, model_id='demo-v1', pixel_area_m2=2.5)
    record = pb.JobRecord(request=request, state=state)
    if state == 'done':
        record.mask_npy = b'mascara'
        record.metrics_json = '{"tiles": 5}'
    if state == 'failed':
        record.error = 'Falha na inferência'
    original = record.SerializeToString()
    node = SimpleNamespace(jobs={'cena': record})

    def get(metadata):
        context = SimpleNamespace(invocation_metadata=lambda: metadata)
        return asyncio.run(Node.GetJob(node, pb.JobKey(job_id='cena'), context))

    light = get(grpc.aio.Metadata(('adgeo-omit-input', '1')))
    expected = pb.JobRecord.FromString(original)
    expected.request.ClearField('image_npy')
    expected.request.ClearField('truth_npy')
    assert light == expected
    assert node.jobs['cena'].SerializeToString() == original
    assert get(()).SerializeToString() == original
    assert get((('adgeo-omit-input', '0'),)).SerializeToString() == original


def test_wait_requests_light_response():
    client = Client.__new__(Client)
    client.leader = AsyncMock(return_value=(1, pb.Status()))
    stub = SimpleNamespace(GetJob=AsyncMock(return_value=pb.JobRecord(state='done')))
    client.stubs = {1: stub}
    asyncio.run(client.wait('cena'))
    assert ('adgeo-omit-input', '1') in stub.GetJob.await_args.kwargs['metadata']


@pytest.mark.parametrize('encoding', ['utf-8', 'utf-8-sig'])
def test_read_config_accepts_optional_bom(tmp_path, encoding):
    path = tmp_path/'cluster.lan.json'
    path.write_text('{"peers":[{"id":1,"address":"192.168.0.10:50051"}]}', encoding=encoding)
    assert read_config(path)['peers'] == [{'id': 1, 'address': '192.168.0.10:50051'}]
