"""统一错误结构：稳定 code + params，前端据此显示本地化文案。

协议约定：所有面向用户的错误（REST detail / WS 事件）只携带
``{"code": <稳定码>, "args": <插值参数>}``；中文 message 仅供日志。
新对局路数不受支持：game.bad_board_size。
难度相关：game.bad_difficulty；engine.human_model_required / human_policy_missing。
段级位不可用时明确报错，不得静默替换为最强 AI。
快速练习不可用等级：game.quick_rank_unavailable；主网策略异常：engine.policy_missing。
变化图的来源对局或手数已失效时返回 variation.stale。
未完局冲突 game.conflict、过期操作 game.stale。恢复记录错误 recovery.invalid / save_failed。
待存终局阻止交接 recovery.result_pending，终局记录无效 recovery.result_invalid。
试下记录错误 trial.invalid / trial.save_failed，与正式棋的写入错误分开处理。
接管的棋谱版本或手数失效 record.stale。
复盘练习的分析依据失效 practice.unavailable。
复盘新结果未通过校验 review.invalid_result。
下载长度、SHA-256 或解压内容异常返回 download.integrity，拒绝启用该文件。
构建或协议不匹配 app.version_mismatch。写操作来源不受信任 app.origin_forbidden。
游标保存失败 record.cursor_failed。
分析等待队列饱和 engine.queue_full，排队超时 engine.queue_timeout。
非本机同源退出报 app.exit_forbidden，外部托管报 app.exit_unavailable，退出中报 app.exiting。
"""

from __future__ import annotations


class PlayGoError(Exception):
    """领域异常基类。

    code 供前端查词典（如 ``move.occupied``）；params 为文案插值参数
    （属性名不得用 args —— 与 BaseException.args 冲突）。
    """

    code = "error.unknown"

    def __init__(
        self, msg: str = "", *, code: str | None = None, params: dict | None = None
    ) -> None:
        super().__init__(msg)
        if code:
            self.code = code
        self.params = params or {}


def err_detail(code: str, params: dict | None = None) -> dict:
    """HTTPException 的 detail 载荷（稳定码 + 插值参数）。"""
    return {"code": code, "args": params or {}}


def payload_of(e: Exception) -> dict:
    """从任意异常提取错误载荷；无码异常给 unknown 兜底。"""
    if isinstance(e, PlayGoError):
        return err_detail(e.code, e.params)
    return err_detail("error.unknown", {"detail": str(e)})


class DownloadError(PlayGoError):
    """下载任务错误。"""


class RecordError(PlayGoError):
    """棋谱导入错误：record.invalid_sgf / unsupported_sgf / too_large / bad_extension。"""

    code = "record.invalid_sgf"
