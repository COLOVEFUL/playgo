"""启动器和后端共用的用户目录选择，只依赖标准库。"""

import os
from pathlib import Path

# 与旧版共用同一字节锁，改名会让同一个目录出现两个写入者。
RECORD_LOCK = ".playgo.lock"


def _has_data(root: Path) -> bool:
    # 准备标记、空目录和缓存都可能先于首次开局产生，不能遮住另一目录里的棋谱。
    engines = root / "engines"
    if (engines / "choice.json").is_file():
        return True
    records = root / "records"
    for path in records.rglob("*"):
        if path.name not in {RECORD_LOCK, ".record-index.json"} and path.is_file():
            return True
    return any(path.is_file() for path in (engines / "downloaded").rglob("*"))


def data_home() -> Path:
    explicit = os.environ.get("IFGO_HOME") or os.environ.get("PLAYGO_HOME")
    if explicit:
        return Path(explicit).resolve()
    base = Path(os.environ.get("LOCALAPPDATA", Path.home())).resolve()
    current, legacy = base / "IfGo", base / "PlayGo"
    if not _has_data(current) and _has_data(legacy):
        return legacy.resolve()
    return current.resolve()
