"""版本保护和会话命令适配。"""

from __future__ import annotations

import logging

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Request,
)

from playgo.errors import err_detail
from playgo.inputs import (
    GameAction,
    NewGameReq,
    RestoreTrialReq,
    SwitchReq,
    TakeoverReq,
    VersionedAction,
    VersionedDeadStones,
    VersionedMove,
    VersionedResign,
)
from playgo.runtime import current_state
from playgo.sessions import SessionError

router = APIRouter()
log = logging.getLogger(__name__)


async def revision_required(request: Request):
    # 接入层拒绝无版本写入。协调器在实际变更前再次检查，避免请求排队期间换局。
    if not await request.body():
        raise HTTPException(409, err_detail("game.stale"))
    body = await request.json()
    if not isinstance(body, dict) or body.get("revision") != current_state().revision:
        raise HTTPException(409, err_detail("game.stale"))


async def run_command(command, req):
    try:
        return await command(req)
    except SessionError as exc:
        raise HTTPException(exc.status, exc.detail) from exc


@router.post("/api/session/new")
async def guarded_new_game(req: NewGameReq) -> dict:
    return await run_command(current_state().sessions.guarded_new_game, req)


@router.post("/api/game/new")
async def new_game(req: NewGameReq) -> dict:
    return await run_command(current_state().sessions.new_game, req)


@router.post("/api/game/suspend")
async def suspend_game(req: GameAction) -> dict:
    return await run_command(current_state().sessions.suspend_game, req)


@router.post("/api/game/restore")
async def restore_game(req: SwitchReq) -> dict:
    return await run_command(current_state().sessions.restore_game, req)


@router.post("/api/game/retry-save")
async def retry_save(req: GameAction) -> dict:
    return await run_command(current_state().sessions.retry_save, req)


@router.post("/api/game/move", dependencies=[Depends(revision_required)])
async def play_move(req: VersionedMove) -> dict:
    return await run_command(current_state().sessions.play_move, req)


@router.post("/api/game/pass", dependencies=[Depends(revision_required)])
async def pass_move(req: VersionedAction) -> dict:
    return await run_command(current_state().sessions.pass_move, req)


@router.post("/api/game/score", dependencies=[Depends(revision_required)])
async def request_score(req: VersionedAction) -> dict:
    return await run_command(current_state().sessions.request_score, req)


@router.post("/api/game/resign", dependencies=[Depends(revision_required)])
async def resign(req: VersionedResign) -> dict:
    return await run_command(current_state().sessions.resign, req)


@router.post("/api/game/undo", dependencies=[Depends(revision_required)])
async def undo(req: VersionedAction) -> dict:
    return await run_command(current_state().sessions.undo, req)


@router.post("/api/game/dead-stones", dependencies=[Depends(revision_required)])
async def set_dead_stones(req: VersionedDeadStones) -> dict:
    return await run_command(current_state().sessions.set_dead_stones, req)


@router.post("/api/game/confirm-score", dependencies=[Depends(revision_required)])
async def confirm_score(req: VersionedAction) -> dict:
    return await run_command(current_state().sessions.confirm_score, req)


@router.post("/api/game/resume", dependencies=[Depends(revision_required)])
async def resume_game(req: VersionedAction) -> dict:
    return await run_command(current_state().sessions.resume_game, req)


@router.post("/api/session/trial")
async def restore_trial(req: RestoreTrialReq) -> dict:
    return await run_command(current_state().sessions.restore_trial, req)


@router.post("/api/session/takeover")
async def guarded_takeover(req: TakeoverReq) -> dict:
    return await run_command(current_state().sessions.guarded_takeover, req)


async def review_takeover(req: TakeoverReq) -> dict:
    return await run_command(current_state().sessions.review_takeover, req)
