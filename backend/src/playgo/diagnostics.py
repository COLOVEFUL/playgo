"""有界、临时、纯本机诊断。只能记录预定义操作、计数、随机查询编号和分段耗时。"""

from __future__ import annotations

import math
import time
from collections import Counter, deque


class Diagnostics:
    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.until = 0.0
        self.counts: Counter[str] = Counter()
        self.errors: deque[dict] = deque(maxlen=12)
        self.samples: deque[dict] = deque(maxlen=512)
        self.allow: dict[str, float] = {}

    @property
    def enabled(self):
        return self.clock() < self.until

    def configure(self, seconds: int):
        if seconds:
            self.samples.clear()
        self.allow.clear()
        self.until = self.clock() + seconds

    def emit(
        self, event: str, kind: str, rid: str, seconds: float = 0.0, *, backend: str | None = None
    ):
        self.counts[event] += 1
        row = {"event": event, "kind": kind, "ms": round(max(0.0, seconds * 1000), 2)}
        if backend in {"eigen", "opencl", "tensorrt"}:
            row["backend"] = backend
        if event in {"timeout", "error", "busy"}:
            self.errors.append(row)
        if self.enabled:
            self.samples.append({**row, "id": rid})
            if kind == "hint" and event == "first":
                if len(self.allow) >= 128:
                    self.allow.pop(next(iter(self.allow)))
                self.allow[rid] = self.clock()

    def render(self, rid: str, accepted: float, paint: float):
        issued = self.allow.pop(rid, None)
        if not self.enabled or issued is None or self.clock() - issued > 60 or paint < accepted:
            return False
        self.emit("accepted", "hint", rid, accepted / 1000)
        self.emit("paint", "hint", rid, paint / 1000)
        return True

    def view(self):
        return {
            "remaining": max(0, math.ceil(self.until - self.clock())),
            "counts": dict(self.counts),
            "recent": list(self.errors),
            "samples": list(self.samples),
        }
