"""单页面背压、断线和顺序独立验证。"""

import asyncio
from unittest.mock import AsyncMock

from playgo.events import EventHub, Peer
from playgo.main import AppState


def test_queue_and_slow_subscriber():
    async def run():
        slow = AsyncMock()
        fast = AsyncMock()
        suspend = asyncio.Event()
        busy = asyncio.Event()

        async def wait_forever():
            await suspend.wait()

        async def block(_):
            busy.set()
            await suspend.wait()

        fast.receive_json = wait_forever
        slow.receive_json = wait_forever
        slow.send_json = block
        hub = EventHub()
        a, b = Peer(slow, capacity=3), Peer(fast, capacity=10)
        hub.peers.update([a, b])
        tasks = [asyncio.create_task(peer.run()) for peer in (a, b)]
        await hub.broadcast({"type": "state", **AppState().view()})
        await busy.wait()
        for seq in range(1, 20):
            await hub.broadcast(
                {
                    "type": "clocks",
                    "state_seq": seq,
                    "revision": "r",
                    "instance_id": "test",
                    "status": "playing",
                    "to_play": 1,
                    "clocks": {},
                }
            )
        assert len(a.queue) == 1
        assert a.queue[-1]["state_seq"] == 19
        for i in range(4):
            await hub.broadcast({"type": "saved", "path": str(i)})
        await a.closed.wait()
        assert a.code == 1013
        assert not b.stopped.is_set()
        assert fast.send_json.await_args.args[0]["path"] == "3"
        await hub.broadcast({"type": "exiting"})
        await asyncio.gather(*tasks)
        assert b.exited.is_set()

    asyncio.run(asyncio.wait_for(run(), 4))


def test_independent_sequences_and_shutdown():
    async def run():
        a, b = AppState(), AppState()
        assert a.view()["instance_id"] != b.view()["instance_id"]
        a.broadcast = AsyncMock()
        a.emit_state()
        a.emit_state()
        await asyncio.gather(*a.notifications)
        assert [x.args[0]["state_seq"] for x in a.broadcast.await_args_list] == [1, 2]
        assert a.view()["state_seq"] == 2
        assert b.view()["state_seq"] == 0

    asyncio.run(run())
