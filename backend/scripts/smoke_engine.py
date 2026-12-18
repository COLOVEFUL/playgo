"""引擎冒烟测试：启动引擎 → 空盘分析 → 校验符号约定与选点 → 引擎包切换往返。

用法: uv run python scripts/smoke_engine.py
"""

import asyncio
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, "src")

from playgo import settings
from playgo.katago import (
    EngineManager,
    KataGoEngine,
    from_kata_coords,
    package_installed,
    read_choice,
    to_kata_coords,
)
from playgo.rules import BLACK

# Windows GBK 控制台打不出 ✓/✅ 等字符时的兜底
if sys.stdout.encoding and sys.stdout.encoding.lower() not in ("utf-8", "utf8"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # ty: ignore[unresolved-attribute]


def test_coords() -> None:
    # (x=3,y=3) 19路 → KataGo "D16"；pass 已在别处覆盖
    assert to_kata_coords(3 + 3 * 19) == "D16", to_kata_coords(3 + 3 * 19)
    assert to_kata_coords(15 + 2 * 19) == "Q17"
    assert from_kata_coords("D16") == 3 + 3 * 19
    assert from_kata_coords("Q17") == 15 + 2 * 19
    print("[OK] 坐标转换")


async def test_difficulties(engine: KataGoEngine, moves: list[tuple[int, int | None]]) -> None:
    for rank in settings.QUICK_RANKS:
        point, ana = await engine.pick_move(
            moves[:2], to_move=1, difficulty=rank, size=19, komi=settings.KOMI, style="rank"
        )
        assert len(ana.policy) == 362
        print(f"[OK] 快速练习 {rank} 选点 {point}")
    diffs = ("20k", "10k", "1d", "9d", "max") if engine.human_model else ("max",)
    for diff in diffs:
        t0 = time.monotonic()
        pt, ana = await engine.pick_move(
            moves[:2], to_move=1, difficulty=diff, size=19, komi=settings.KOMI
        )
        assert diff == "max" or len(ana.human_policy) == 362
        print(f"[OK] {diff} 选点 {pt} 用时 {time.monotonic() - t0:.1f}s")


async def test_small_boards(engine: KataGoEngine) -> None:
    """小棋盘除了能落子，还须返回真实的目差与归属，不能只校验数组长度。"""
    for size in (9, 13):
        low = 2 if size == 9 else 3
        corner = low * (size + 1)
        area = size * size
        moves: list[tuple[int, int | None]] = [(1, corner), (2, area - 1 - corner)]
        ana = await engine.analyze(moves, to_move=BLACK, max_visits=40, size=size, komi=6.5)
        assert len(ana.ownership) == area
        assert any(abs(v) > 0.12 for v in ana.ownership), "引擎未给出有效归属"
        assert ana.best_moves
        assert all(0 <= m["point"] < area for m in ana.best_moves)
        for style in ("rank", "human") if engine.human_model else ("rank",):
            point, result = await engine.pick_move(
                moves, BLACK, "10k", style=style, size=size, komi=6.5
            )
            assert point is not None
            assert 0 <= point < area
            assert len(result.policy if style == "rank" else result.human_policy) == area + 1
        print(f"[OK] {engine.backend} {size} 路策略与形势，目差 {ana.score_lead_black:+.1f}")


async def test_active(mgr: EngineManager) -> None:
    t0 = time.monotonic()
    engine = await mgr.ensure_started()
    print(f"[OK] 引擎就绪 {engine.describe()} 用时 {time.monotonic() - t0:.1f}s")
    active = next(pkg["id"] for pkg in mgr.status()["packages"] if pkg["active"])
    assert active == mgr.selected_id, f"启动回落: {mgr.selected_id} → {active}"

    # 空盘分析（首次含 OpenCL 调优）
    t0 = time.monotonic()
    ana = await engine.analyze([], to_move=BLACK, max_visits=40, size=19, komi=settings.KOMI)
    dt = time.monotonic() - t0
    print(
        f"[OK] 空盘分析 {dt:.1f}s 黑胜率={ana.winrate_black:.3f} "
        f"目差={ana.score_lead_black:+.1f} visits={ana.visits}"
    )
    top = ana.best_moves[:3]
    for m in top:
        print(
            f"     候选 order={m['order']} point={m['point']} "
            f"prior={m['prior']:.3f} 黑胜率={m['winrate_black']:.3f}"
        )
    assert 0.25 < ana.winrate_black < 0.65, f"空盘黑胜率异常: {ana.winrate_black}"
    assert top, "应有候选着法"
    # 星位/小目一类点位（空盘 KataGo 最优通常是角部）
    assert all(0 <= m["point"] < 361 for m in top)

    # 下了几手后再分析，验证 ownership 符号。该局面轮白走（to_move=2）——
    # 引擎输出已钉死黑方视角，轮谁走都不翻转；若回归“按行棋方翻转”的旧 bug
    # 会在此直接断言失败。注意取“棋子本点”而非 2-2 空点：后者常因预期点三三
    # 入侵被网络判为对方势力，符号不稳定，不能用作视角校验。
    moves: list[tuple[int, int | None]] = [(1, 3 + 3 * 19), (2, 15 + 15 * 19), (1, 15 + 3 * 19)]
    t0 = time.monotonic()
    ana2 = await engine.analyze(moves, to_move=2, max_visits=40, size=19, komi=settings.KOMI)
    own = ana2.ownership
    black_stone = own[3 + 3 * 19]  # 黑星位(3,3)本点
    white_stone = own[15 + 15 * 19]  # 白星位(15,15)本点
    print(
        f"[OK] 3手后分析 {time.monotonic() - t0:.1f}s 黑子ownership={black_stone:+.2f} "
        f"白子ownership={white_stone:+.2f} 黑胜率={ana2.winrate_black:.3f} "
        f"目差={ana2.score_lead_black:+.1f}"
    )
    assert black_stone > 0.3, "黑子本点 ownership 应为正（黑视角，与轮谁走无关）"
    assert white_stone < -0.3, "白子本点 ownership 应为负"
    # winrate 与 scoreLead 同侧（都从黑方视角）：跨字段视角一致性
    assert (ana2.winrate_black < 0.5) == (ana2.score_lead_black < 0), (
        f"winrate({ana2.winrate_black:.3f}) 与目差({ana2.score_lead_black:+.1f}) 视角不一致"
    )

    # AI 选点（各难度）
    await test_difficulties(engine, moves)
    await test_small_boards(engine)

    # 每个已装包均须真正启动并返回分析，后端相同、模型不同也不能误判成功。
    for key, pkg in settings.PACKAGES.items():
        if not package_installed(pkg) or key == active:
            continue
        t0 = time.monotonic()
        engine = await mgr.select(key)
        assert engine.backend == pkg.backend, engine.describe()
        assert engine.model == pkg.runtime_model, engine.describe()
        assert read_choice() == key
        print(f"[OK] select('{key}') → {engine.describe()} 用时 {time.monotonic() - t0:.1f}s")
        await test_small_boards(engine)
        ana3 = await engine.analyze([], to_move=BLACK, max_visits=20, size=19, komi=settings.KOMI)
        assert 0.2 < ana3.winrate_black < 0.7, f"空盘黑胜率异常: {ana3.winrate_black}"
        print(
            f"[OK] {key} 空盘分析 黑胜率={ana3.winrate_black:.3f} "
            f"目差={ana3.score_lead_black:+.1f} visits={ana3.visits}"
        )


async def main() -> None:
    test_coords()
    mgr = EngineManager()
    # 先读取用户选择，测试切换时只在临时目录写入偏好。
    with (
        TemporaryDirectory() as tmp,
        patch("playgo.katago._choice_path", return_value=Path(tmp) / "choice.json"),
    ):
        try:
            await test_active(mgr)
        finally:
            await mgr.shutdown()
    print("全部通过 ✅")


if __name__ == "__main__":
    asyncio.run(main())
