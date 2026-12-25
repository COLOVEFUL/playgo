"""从实际应用路由与传输模型导出静态协议，不启动后台服务。"""

import json
import sys
from pathlib import Path

from pydantic import TypeAdapter
from playgo import contracts as wire
from playgo.main import app

ROOT = Path(__file__).resolve().parents[1] / "contracts"


def emit(name, document):
    target = ROOT / name
    text = json.dumps(document, sort_keys=True, ensure_ascii=False, indent=2) + "\n"
    if "--check" in sys.argv:
        if not target.exists() or target.read_text("utf-8") != text:
            raise SystemExit(f"协议有变动，运行 npm run contracts 更新 {target}")
    else:
        ROOT.mkdir(exist_ok=True)
        target.write_text(text, "utf-8", newline="\n")


emit("openapi.json", app.openapi())
emit(
    "frames.json",
    {
        name: TypeAdapter(model).json_schema(mode="serialization")
        for name, model in {
            "SessionView": wire.SessionView,
            "StateEvent": wire.StateEvent,
            "WsEvent":wire.WsEvent,
            "ClocksEvent": wire.ClocksEvent,
            "ReviewControlReply": wire.ReviewControlReply,
            "ReviewEvent": wire.ReviewEvent,
            "HintLine": wire.HintFrame | wire.Failure,
            "VariationLine": wire.VariationFrame | wire.Failure,
        }.items()
    },
)
