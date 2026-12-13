import asyncio
import json
import grpc
import numpy as np
import pytest
from scripts.demo import Cluster, scenario, stable_leader
from adgeo.client import Client
from adgeo.dataset import synthetic_scene
from adgeo.proto import cluster_pb2 as pb
from adgeo.tiles import encode, decode


@pytest.mark.parametrize('failure', ['none', 'worker', 'leader'])
def test_real_grpc_and_crash_recovery(tmp_path, failure):
    result = asyncio.run(scenario(tmp_path/failure, failure))
    assert result['passed']
    assert result['tiles'] > 3


def test_idempotency_stale_election_and_restart(tmp_path):
    async def run():
        cluster = Cluster(tmp_path, delay=0)
        cluster.start_all()
        client = Client(cluster.cfg)
        try:
            await stable_leader(client, 3, [1, 2, 3])
            image, truth = synthetic_scene(64, 64)
            request = pb.JobRequest(job_id='idempotente', image_npy=encode(image),
                truth_npy=encode(truth), tile_size=64, overlap=16, model_id='demo-v1')
            await client.submit(request)
            first = await client.wait(request.job_id)
            await client.submit(request)
            second = await client.wait(request.job_id)
            assert first.mask_npy == second.mask_npy
            altered = pb.JobRequest.FromString(request.SerializeToString())
            altered.overlap = 0
            with pytest.raises(grpc.RpcError) as error:
                await client.stubs[3].SubmitJob(altered, timeout=2)
            assert error.value.code() == grpc.StatusCode.ALREADY_EXISTS
            with pytest.raises(grpc.RpcError) as invalid:
                await client.stubs[1].Election(pb.ElectionMessage(
                    round=pb.Round(counter=0, initiator=1), candidate_id=1), timeout=2)
            assert invalid.value.code() == grpc.StatusCode.INVALID_ARGUMENT
            # A cópia em disco permite recuperação inclusive após reinício do peer.
            cluster.stop(3)
            await stable_leader(client, 2, [1, 2])
            recovered = await client.wait(request.job_id)
            assert recovered.mask_npy == first.mask_npy
            cluster.start(3)
            await stable_leader(client, 3, [1, 2, 3])
            # A rodada 1 é agora anterior à eleição provocada pela falha/reentrada.
            ack = await client.stubs[1].Election(pb.ElectionMessage(
                round=pb.Round(counter=1, initiator=1), candidate_id=1), timeout=2)
            assert not ack.ok
            recovered = await client.wait(request.job_id)
            assert recovered.mask_npy == first.mask_npy
        finally:
            await client.close()
            cluster.close()
    asyncio.run(run())


def test_two_nodes_are_sufficient(tmp_path):
    async def run():
        cluster = Cluster(tmp_path, count=2, delay=0)
        cluster.start_all()
        client = Client(cluster.cfg)
        try:
            await stable_leader(client, 2, [1, 2])
            image, truth = synthetic_scene(64, 96)
            await client.submit(pb.JobRequest(job_id='dois-nos', image_npy=encode(image),
                truth_npy=encode(truth), tile_size=32, overlap=8, model_id='demo-v1'))
            result = await client.wait('dois-nos')
            assert json.loads(result.metrics_json)['dice'] == 1
            assert decode(result.mask_npy).shape == (64, 96)
        finally:
            await client.close()
            cluster.close()
    asyncio.run(run())
