"""Regressões de idempotência quando um cliente repete SubmitJob."""
import asyncio
from unittest.mock import AsyncMock
import grpc
import numpy as np
import pytest
from adgeo.node import Node
from adgeo.predictor import DemoPredictor
from adgeo.proto import cluster_pb2 as pb
from adgeo.tiles import encode


class Aborted(Exception):
    def __init__(self, code):
        self.code = code


class Context:
    async def abort(self, code, details):
        raise Aborted(code)


def make_node(directory):
    cfg = {'peers': [{'id': 1, 'address': '127.0.0.1:1'},
                     {'id': 2, 'address': '127.0.0.1:2'}]}
    node = Node(1, cfg, directory, DemoPredictor())
    node.leader = 1
    return node


def request():
    return pb.JobRequest(job_id='reenvio', model_id='demo-v1', tile_size=32,
                         image_npy=encode(np.ones((1, 32, 32), np.float32)))


def complete(req):
    return pb.JobRecord(request=req, state='done', metrics_json='{}',
                        mask_npy=encode(np.ones((32, 32), np.uint8)))


def test_duplicate_during_completion_does_not_reopen_done(tmp_path):
    async def run():
        node = make_node(tmp_path)
        req = request()
        node.save(pb.JobRecord(request=req, state='queued'))
        submit_started = asyncio.Event()
        finished = asyncio.Event()
        replica_calls = []

        async def delayed_replication(record):
            replica_calls.append(record.state)
            # Na implementação antiga, a conclusão acontecia enquanto a
            # submissão repetida aguardava esta réplica, antes de salvar queued.
            await finished.wait()
            return [2]

        node.replicate = delayed_replication

        async def submit_again():
            submit_started.set()
            return await node.SubmitJob(req, Context())

        async def finish_job():
            await submit_started.wait()
            node.save(complete(req))
            finished.set()

        try:
            await asyncio.wait_for(asyncio.gather(submit_again(), finish_job()), timeout=2)
            assert node.jobs[req.job_id] == complete(req)
            assert replica_calls == []
        finally:
            await node.close()
    asyncio.run(run())


def test_existing_done_can_be_returned_without_live_replica(tmp_path):
    async def run():
        node = make_node(tmp_path)
        req = request()
        expected = complete(req)
        node.save(expected)
        node.replicate = AsyncMock(return_value=[])
        try:
            assert await node.SubmitJob(req, Context()) == expected
            node.replicate.assert_not_awaited()
        finally:
            await node.close()
    asyncio.run(run())


def test_leadership_is_rechecked_after_submit_lock(tmp_path):
    async def run():
        node = make_node(tmp_path)
        req = request()
        node.replicate = AsyncMock(return_value=[2])
        await node.submit_lock.acquire()
        task = asyncio.create_task(node.SubmitJob(req, Context()))
        try:
            await asyncio.sleep(0)  # o RPC está bloqueado na aquisição do lock
            node.leader = 2
            node.submit_lock.release()
            with pytest.raises(Aborted) as error:
                await task
            assert error.value.code == grpc.StatusCode.FAILED_PRECONDITION
            assert req.job_id not in node.jobs
            node.replicate.assert_not_awaited()
        finally:
            if node.submit_lock.locked():
                node.submit_lock.release()
            if not task.done():
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
            await node.close()
    asyncio.run(run())
