"""每个连接仅一个写任务。慢连接不会阻塞游戏线程和其他订阅者。"""

from __future__ import annotations

import asyncio
import contextlib
import time
from collections import deque
from typing import TYPE_CHECKING

from fastapi import WebSocketDisconnect

from playgo.contracts import ws_event

if TYPE_CHECKING:
    from fastapi import WebSocket


class Peer:
    def __init__(self, socket: WebSocket, capacity: int = 32, timeout: float = 3.0):
        self.socket = socket
        self.capacity = capacity
        self.timeout = timeout
        self.queue: deque[dict] = deque()
        self.wake = asyncio.Event()
        self.stopped = asyncio.Event()
        self.exited = asyncio.Event()
        self.closed = asyncio.Event()
        self.code = 1000

    def offer(self, frame: dict) -> None:
        if self.stopped.is_set():
            return
        if frame["type"] == "exiting":
            self.queue.clear()
        elif (
            frame["type"] == "clocks"
            and self.queue
            and self.queue[-1]["type"] == "clocks"
            and self.queue[-1].get("revision") == frame.get("revision")
        ):
            if self.queue[-1]["state_seq"] >= frame["state_seq"]:
                return
            self.queue.pop()
        if len(self.queue) >= self.capacity:
            self.code = 1013
            self.stopped.set()
            return
        self.queue.append(frame)
        self.wake.set()

    async def _writer(self) -> None:
        while True:
            await self.wake.wait()
            frame = self.queue.popleft()
            if not self.queue:
                self.wake.clear()
            async with asyncio.timeout(self.timeout):
                ws_event.validate_python(frame, strict=True)
                await self.socket.send_json(frame)
            if frame["type"] == "exiting":
                self.exited.set()
                return

    async def _reader(self) -> None:
        while True:
            message = await self.socket.receive_json()
            if isinstance(message, dict) and message.get("type") == "ping":
                self.offer({"type": "pong", "t": time.time()})

    async def run(self) -> None:
        tasks = [
            asyncio.create_task(coro)
            for coro in (self._reader(), self._writer(), self.stopped.wait())
        ]
        try:
            done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                task.result()
        except TimeoutError:
            self.code = 1013
        except (WebSocketDisconnect, RuntimeError, OSError, ValueError):
            pass
        finally:
            self.stopped.set()
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            self.queue.clear()
            with contextlib.suppress(TimeoutError, WebSocketDisconnect, RuntimeError, OSError):
                async with asyncio.timeout(0.4):
                    await self.socket.close(code=self.code)
            self.closed.set()


class EventHub:
    def __init__(self):
        self.peers: set[Peer] = set()

    async def connect(self, socket: WebSocket, state, engine):
        await socket.accept()
        peer = Peer(socket)
        self.peers.add(peer)
        try:
            peer.offer({"type": "state", **state()})
            peer.offer({"type": "engine", "engine": engine()})
            await peer.run()
        finally:
            self.peers.discard(peer)

    async def broadcast(self, event: dict):
        peers = tuple(self.peers)
        for peer in peers:
            peer.offer(event)
        if event["type"] == "exiting":
            with contextlib.suppress(TimeoutError):
                async with asyncio.timeout(0.8):
                    await asyncio.gather(*(p.exited.wait() for p in peers))

    async def close(self):
        peers = tuple(self.peers)
        for peer in peers:
            peer.stopped.set()
        if peers:
            with contextlib.suppress(TimeoutError):
                async with asyncio.timeout(1):
                    await asyncio.gather(*(p.closed.wait() for p in peers))
