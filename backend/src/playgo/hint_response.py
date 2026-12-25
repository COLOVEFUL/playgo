"""对局与复盘快搜的公共投影。"""

from playgo import settings
from playgo.katago import Analysis


def hint_data(ana: Analysis, to_play: int, move_count: int) -> dict:
    return {
        "to_play": to_play,
        "move_count": move_count,
        "winrate_black": ana.winrate_black,
        "score_lead_black": ana.score_lead_black,
        "recommend_pass": ana.top_is_pass,
        "pass_winrate_black": ana.pass_winrate_black,
        "pass_score_lead_black": ana.pass_score_lead_black,
        "moves": [
            {
                "point": m["point"],
                "pv": m.get("pv") or [m["point"]],
                "winrate_black": m["winrate_black"],
                "score_lead_black": m["score_lead_black"],
                "order": m["order"],
            }
            for m in ana.best_moves[: settings.HINT_MOVE_COUNT]
        ],
    }
