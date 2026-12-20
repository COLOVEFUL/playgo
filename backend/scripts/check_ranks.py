"""快速练习与同档 Human SL 交换黑白实测，沿用已选引擎，不修改棋谱、偏好或当前对局。

用法：uv run python scripts/check_ranks.py --rank 10k --pairs 6 --plies 150
"""

import argparse
import asyncio
import random
from statistics import mean

from playgo import settings
from playgo.katago import EngineManager, KataGoEngine
from playgo.rules import BLACK, WHITE, Board, opponent


async def compare(
    engine: KataGoEngine, rank: str, quick_color: int, plies: int
) -> tuple[int, float]:
    """使用应用的实际选点路径，以截断局面主模型目差衡量偏向。"""
    board = Board(size=19, komi=7.5)
    color = BLACK
    moves: list[tuple[int, int | None]] = []
    for _ in range(plies):
        point, _ = await engine.pick_move(
            moves,
            color,
            rank,
            style="rank" if color == quick_color else "human",
            size=board.size,
            komi=board.komi,
        )
        board.play(color, point)
        moves.append((color, point))
        color = opponent(color)
        if board.is_over_by_passes():
            break
    final = await engine.analyze(
        moves, to_move=color, size=board.size, komi=board.komi, max_visits=200
    )
    return len(moves), final.score_lead_black * (1 if quick_color == BLACK else -1)


async def run(rank: str, pairs: int, plies: int, seed: int) -> None:
    random.seed(seed)
    manager = EngineManager()
    if not manager.status()["human_sl"]["installed"]:
        msg = "请先下载 Human SL 人类棋风模型。"
        raise SystemExit(msg)
    try:
        engine = await manager.ensure_started()
        print(engine.describe(), flush=True)
        print(f"19 路，贴 7.5 目，{rank}，最多 {plies} 手，随机种子 {seed}")
        leads = []
        for pair in range(pairs):
            for color in (BLACK, WHITE):
                count, lead = await compare(engine, rank, color, plies)
                leads.append(lead)
                side = "黑" if color == BLACK else "白"
                print(f"第 {pair + 1} 组 快速执{side}，第 {count} 手 {lead:+.1f} 目", flush=True)
        ahead = sum(lead > 0 for lead in leads)
        print(f"快速练习领先 {ahead}/{len(leads)}，平均 {mean(leads):+.1f} 目。")
        print("截断目差仅用于比较两种策略，不能当作终局胜率或真人定级。")
    finally:
        await manager.shutdown()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rank", choices=settings.QUICK_RANKS, default="10k")
    parser.add_argument("--pairs", type=int, default=1)
    parser.add_argument("--plies", type=int, default=150)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    if args.pairs < 1 or args.plies < 1:
        parser.error("交换组数和手数必须为正整数")
    asyncio.run(run(args.rank, args.pairs, args.plies, args.seed))
