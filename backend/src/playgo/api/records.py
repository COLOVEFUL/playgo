"""棋谱库及保存游标。"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import uuid

from fastapi import (
    APIRouter,
    HTTPException,
    Request,
)

from playgo import contracts as wire
from playgo import runtime, settings
from playgo.errors import RecordError, err_detail
from playgo.inputs import (
    CursorReq,
)
from playgo.library import library_index
from playgo.record_import import EXTENSIONS, import_text
from playgo.records.source import _load_record, _read_review_analysis, _record_key
from playgo.runtime import current_state

router = APIRouter()
log = logging.getLogger(__name__)


@router.get(
    "/api/records",
    response_model=wire.Catalog | list[wire.RecordItem],
    response_model_exclude_unset=True,
)
async def records(
    offset: int = 0, limit: int = 30, meta: bool = False, refresh: bool = False
) -> dict | list[dict]:
    library = library_index()
    library.start(force=refresh, verify=refresh)
    if not library.first.is_set():
        if meta:
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(library.first.wait(), 0.07)
        else:
            await library.first.wait()
    page = library.page(max(0, offset), min(100, max(1, limit)), current_state().reviews.active)
    return page if meta else page["items"]


@router.post("/api/records/cursor", response_model=wire.Ack, response_model_exclude_unset=True)
async def remember_cursor(req: CursorReq) -> dict:
    library = library_index()
    if req.file not in library.entries:
        library.start(force=True)
        if library.task:
            await asyncio.shield(library.task)
    saved = library.remember(req.file, req.record_version, req.moves)
    if saved:
        await library.flush()
        if library.view_error:
            raise HTTPException(503, err_detail("record.cursor_failed"))
    return {"ok": saved}


@router.post(
    "/api/records/import",
    response_model=wire.FileReply,
    openapi_extra={
        "requestBody": {
            "required": True,
            "description": "原始棋谱，最大 2 MiB",
            "content": {
                mime: {"schema": {"type": "string", "format": "binary"}}
                for mime in ("application/octet-stream", "application/x-go-sgf", "text/plain")
            },
        }
    },
    response_model_exclude_unset=True,
)
async def import_record(request: Request, filename: str) -> dict:
    """接收原始文件，不依赖 multipart；校验成功才以 SGF 写入独立棋谱库路径。"""
    extension = filename.lower().rpartition(".")[2]
    if "." not in filename or extension not in EXTENSIONS:
        raise HTTPException(400, err_detail("record.bad_extension"))
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > settings.RECORD_IMPORT_MAX_BYTES:
            raise HTTPException(413, err_detail("record.too_large", {"max_mb": 2}))
        raw.extend(chunk)
    try:
        text = import_text(bytes(raw), extension)
    except RecordError as exc:
        raise HTTPException(400, err_detail(exc.code, exc.params)) from exc
    except (ValueError, LookupError, OverflowError) as exc:
        raise HTTPException(400, err_detail("record.invalid_sgf")) from exc
    folder = runtime.records_dir() / "imported"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{uuid.uuid4().hex}.sgf"
    target.write_text(text, encoding="utf-8", newline="")
    current_state().refresh_records()
    return {"file": target.relative_to(runtime.records_dir()).as_posix()}


@router.get(
    "/api/records/{file_path:path}",
    response_model=wire.RecordDetail,
    response_model_exclude_unset=True,
)
async def record_detail(file_path: str) -> dict:
    g, f, version = await asyncio.to_thread(_load_record, file_path)
    file_path = _record_key(f)
    analysis = await asyncio.to_thread(_read_review_analysis, f, g)
    if analysis and analysis.get("record_version", version) != version:
        analysis = None
    if analysis:
        # 完整旧缓存可能只有可靠的根值。可选元数据不能影响原谱回放。
        analysis = wire.cached_analysis(analysis)
    return {
        "file": file_path,
        "record_version": version,
        "player_color": g.player_color
        if not file_path.replace("\\", "/").startswith("imported/")
        else None,
        "takeover_with_move": True,  # 旧服务会静默忽略 point，前端据此启用点击试下
        "size": g.size,
        "komi": g.komi,
        "black": g.black_name,
        "white": g.white_name,
        "result": g.result,
        "date": g.date,
        "initial_stones": [{"color": c, "point": p} for c, p in g.initial_stones],
        "initial_player": g.initial_player,
        "moves": [{"color": c, "point": p} for c, p in g.moves],
        "analysis": analysis,
    }
