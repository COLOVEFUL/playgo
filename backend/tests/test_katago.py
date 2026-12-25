"""KataGo 封装的纯逻辑测试（不启动真实引擎）。"""

import asyncio
import json
import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from playgo import settings
from playgo.katago import Analysis, EngineError, KataGoEngine, from_kata_coords, to_kata_coords
from playgo.rules import WHITE


def test_coord_roundtrip():
    assert to_kata_coords(3 + 3 * 19) == "D16"
    assert to_kata_coords(15 + 2 * 19) == "Q17"
    assert from_kata_coords("D16") == 3 + 3 * 19
    assert from_kata_coords("Q17") == 15 + 2 * 19


@pytest.mark.parametrize("size", [9, 13, 19])
def test_every_intersection_roundtrips(size):
    for point in range(size**2):
        coord = to_kata_coords(point, size)
        assert not coord.startswith("I")
        assert from_kata_coords(coord, size) == point


def test_auto_timeout_scales_with_visits_and_backend():
    gpu = KataGoEngine(Path("x"), Path("y"), "opencl")
    cpu = KataGoEngine(Path("x"), Path("y"), "eigen")
    assert gpu.auto_timeout(200) == 60.0  # 触及下限
    assert gpu.auto_timeout(800) == 126.0  # 30 + 800*0.12（困难档 GPU）
    assert cpu.auto_timeout(160) == 430.0  # 30 + 160*2.5（困难档 CPU 回退）


@pytest.mark.parametrize("backend", ["opencl", "eigen", "tensorrt"])
def test_engine_has_parallel_slots_for_hints_and_territory(monkeypatch, backend):
    launch = AsyncMock(side_effect=OSError)
    monkeypatch.setattr(asyncio, "create_subprocess_exec", launch)
    engine = KataGoEngine(Path("test.exe"), Path("model"), backend)
    old_path = os.environ.get("PATH")
    with pytest.raises(EngineError):
        asyncio.run(engine.start())
    assert launch.await_args is not None
    cmd = launch.await_args.args
    overrides = cmd[cmd.index("-override-config") + 1].split(",")
    assert "numAnalysisThreads=2" in overrides
    env = launch.await_args.kwargs["env"]
    if backend == "tensorrt":
        assert env["PATH"].split(os.pathsep)[:2] == [str(p) for p in settings.nvidia_dirs()]
    else:
        assert env is None
    assert os.environ.get("PATH") == old_path


def _fake_data() -> dict:
    """黑方大优局面的引擎原始输出（reportAnalysisWinratesAs=BLACK 语义）。"""
    return {
        "rootInfo": {"winrate": 0.73, "scoreLead": 5.2, "visits": 64},
        "ownership": [0.9] * 361,
        "moveInfos": [
            {"move": "C6", "order": 1, "prior": 0.2, "winrate": 0.72, "scoreLead": 5.0},
            {"move": "Q16", "order": 0, "prior": 0.5, "winrate": 0.74, "scoreLead": 5.6},
            {"move": "pass", "order": 2, "prior": 0.01, "winrate": 0.4, "scoreLead": 0.0},
        ],
    }


def test_normalize_is_black_perspective_even_when_white_to_move():
    """引擎输出本身即黑方视角：轮白走也绝不能按行棋方翻转（历史 bug 回归测试）。"""
    eng = KataGoEngine(Path("x"), Path("y"), "eigen")
    ana = eng._normalize(_fake_data(), to_move=WHITE, size=19)
    assert isinstance(ana, Analysis)
    assert ana.winrate_black == 0.73  # 不翻转
    assert ana.score_lead_black == 5.2
    assert ana.ownership[0] == 0.9
    assert ana.to_move == WHITE  # 仅记录，不参与换算


def test_normalize_move_infos_sorted_and_pass_filtered():
    eng = KataGoEngine(Path("x"), Path("y"), "eigen")
    ana = eng._normalize(_fake_data(), to_move=WHITE, size=19)
    assert [m["point"] for m in ana.best_moves] == [
        from_kata_coords("Q16", 19),
        from_kata_coords("C6", 19),
    ]  # 按 order 排序，pass 被过滤
    assert ana.best_moves[0]["winrate_black"] == 0.74
    assert ana.best_moves[0]["score_lead_black"] == 5.6
    assert ana.pass_winrate_black == 0.4
    assert ana.pass_score_lead_black == 0.0
    assert not ana.top_is_pass


def test_top_pass_winrate_is_distinct_from_root():
    data = _fake_data()
    data["moveInfos"] = [{"move": "PASS", "order": 0, "winrate": 0.69, "scoreLead": -1.5}]
    eng = KataGoEngine(Path("x"), Path("y"), "eigen")
    ana = eng._normalize(data, to_move=WHITE, size=19)
    assert ana.top_is_pass
    assert ana.pass_winrate_black == 0.69
    assert ana.pass_score_lead_black == -1.5
    assert ana.winrate_black == 0.73
    assert not ana.best_moves


@pytest.mark.parametrize("case", ["empty", "missing", "bad_top", "missing_point"])
def test_review_rejects_malformed_raw_response_before_normalizing(case):
    engine = KataGoEngine(Path("x"), Path("y"), "eigen")
    root = {"winrate": 0.6, "scoreLead": 1.0}
    move = {**root, "move": "A2", "order": 0}
    data = {"rootInfo": root, "ownership": [0.5] * 81, "moveInfos": [move]}
    if case == "empty":
        data["ownership"] = []
    elif case == "missing":
        del root["winrate"]
    elif case == "bad_top":
        move["move"] = "A55"
    else:
        del move["move"]
    with pytest.raises(EngineError) as exc:
        engine._normalize(data, WHITE, 9, strict_review=True)
    assert exc.value.code == "review.invalid_result"


def test_normalize_handles_missing_fields():
    eng = KataGoEngine(Path("x"), Path("y"), "eigen")
    with pytest.raises(EngineError) as err:
        eng._normalize({}, to_move=WHITE, size=19)
    assert err.value.code == "review.invalid_result"


@pytest.mark.parametrize("during", [True, False])
@pytest.mark.parametrize("fault", ["missing", "turn", "color", "estimate", "ownership"])
def test_invalid_wire_response_isolated(monkeypatch, during, fault):
    async def scenario():
        eng = KataGoEngine(Path("x"), Path("y"), "eigen")
        eng.ready = True
        queries = []

        def write(raw):
            q = json.loads(raw)
            if not q.get("action"):
                queries.append(q["id"])

        proc = SimpleNamespace(
            returncode=None, stdin=SimpleNamespace(write=write, drain=AsyncMock())
        )
        monkeypatch.setattr(eng, "proc", proc)
        reports = []
        tasks = [
            asyncio.create_task(
                eng.analyze(
                    [(1, 0)], to_move=WHITE, size=9, max_visits=80, on_update=reports.append
                )
            )
            for _ in range(2)
        ]
        await asyncio.sleep(0)
        valid = {
            "turnNumber": 1,
            "rootInfo": {"currentPlayer": "W", "visits": 7, "winrate": 0.65, "scoreLead": 1.2},
            "ownership": [0.0] * 81,
        }
        frame = {**valid, "id": queries[0], "isDuringSearch": during}
        if fault == "missing":
            frame["rootInfo"] = {"visits": 3, "currentPlayer": "W"}
        if fault == "color":
            frame["rootInfo"] = dict(valid["rootInfo"], currentPlayer="B")
        if fault == "turn":
            frame["turnNumber"] = 0
        if fault == "estimate":
            frame["rootInfo"] = dict(valid["rootInfo"], winrate=1.2)
        if fault == "ownership":
            frame["ownership"] = [0.0]
        eng._handle_stdout_line(json.dumps(frame))
        for rid in queries:
            eng._handle_stdout_line(json.dumps(dict(valid, id=rid)))
        with pytest.raises(EngineError) as error:
            await tasks[0]
        assert error.value.code == "review.invalid_result"
        assert not reports
        assert (await tasks[1]).winrate_black == 0.65
        assert not eng._pending

    asyncio.run(scenario())
