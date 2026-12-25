"""全局配置：路径、用时规则、AI 难度档位（棋力对照）。"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent.parent  # backend/
PROJECT_DIR = BASE_DIR.parent  # 仓库根
PROTOCOL = 2
RELEASE = PROJECT_DIR / "release.json"
BUILD_ID = json.loads(RELEASE.read_text("utf-8"))["build"] if RELEASE.is_file() else "source"
HOME = Path(
    os.environ.get("PLAYGO_HOME", Path(os.environ.get("LOCALAPPDATA", Path.home())) / "PlayGo")
).resolve()
ENGINES_DIR = (HOME if RELEASE.is_file() else BASE_DIR) / "engines"
BUNDLED_DIR = BASE_DIR / "engines/bundled"
DOWNLOADED_DIR = ENGINES_DIR / "downloaded"
RECORDS_DIR = HOME / "records" if RELEASE.is_file() else PROJECT_DIR / "records"
RECORD_IMPORT_MAX_BYTES = 2 * 1024 * 1024  # 本地SGF导入上限，流式读取防止无界内存占用
FRONTEND_DIST = PROJECT_DIR / "frontend" / "dist"
LOGS_DIR = ENGINES_DIR / "logs"


def prepare_engine_dirs() -> None:
    for folder in (ENGINES_DIR, BUNDLED_DIR, DOWNLOADED_DIR, LOGS_DIR):
        folder.mkdir(parents=True, exist_ok=True)


HOST = "127.0.0.1"
PORT = 8900

BOARD_SIZES = (9, 13, 19)  # 新对局可选路数；导入棋谱和试下仍沿用原谱尺寸
BOARD_SIZE = 19  # 旧客户端省略 size 时的默认值
KOMI = 7.5

# 新版独立安装，避免 Windows 正在使用的旧 exe 和 DLL 被覆盖。
KATAGO_VERSION = "v1.19.0"
KATAGO_RELEASE = f"https://github.com/lightvector/KataGo/releases/download/{KATAGO_VERSION}"
TENSORRT_FOLDER = "tensorrt-libs-v10.16.1.11"
CUDA_FOLDER = "cuda-runtime-v13.2.86"
TRANSFORMER_MODEL_NAME = "kata1-tf3-b11c768-s12802M-d6703M.bin.gz"
URL_TRANSFORMER_MODEL = (
    f"https://media.katagotraining.org/uploaded/networks/models/kata1/{TRANSFORMER_MODEL_NAME}"
)
URL_STRONG_MODEL = (
    "https://media.katagotraining.org/uploaded/networks/models/kata1/"
    "kata1-b18c384nbt-s9996604416-d4316597426.bin.gz"
)
STRONG_MODEL_NAME = "kata1-b18c384nbt.bin.gz"
HUMAN_MODEL_NAME = "b18c384nbt-humanv0.bin.gz"
URL_HUMAN_MODEL = (
    "https://github.com/lightvector/KataGo/releases/download/v1.15.0/b18c384nbt-humanv0.bin.gz"
)

# CPU 轻量网络使用官方 g170 扩展训练版。旧版 lionffen 仅针对 19 路训练，
# 在实测局面中归属全为零，不能用于小棋盘的形势判断和自动点目。
URL_LITE_MODEL = (
    "https://katagoarchive.org/g170/neuralnets/g170e-b10c128-s1141046784-d204142634.bin.gz"
)
LITE_MODEL_NAME = "g170e-b10c128.bin.gz"
LEGACY_LITE_MODEL_NAME = "lionffen_b6c64.txt.gz"


def engine_dir(backend: str) -> Path:
    base = BUNDLED_DIR if backend == "eigen" else DOWNLOADED_DIR
    return base / f"{backend}-{KATAGO_VERSION}"


def nvidia_dirs() -> tuple[Path, Path]:
    """仅供 TensorRT 子进程加载的本地 DLL 目录。"""
    return (
        DOWNLOADED_DIR / TENSORRT_FOLDER / "tensorrt_libs",
        DOWNLOADED_DIR / CUDA_FOLDER / "nvidia/cu13/bin/x86_64",
    )


@dataclass(frozen=True)
class EnginePackage:
    """一个可选择的引擎包：后端 exe + 配套网络 + 所需下载项 id。"""

    id: str
    backend: str  # eigen / opencl / tensorrt
    exe: Path
    model: Path
    items: tuple[str, ...]  # downloader._items() 的 id

    @property
    def runtime_exe(self) -> Path:
        """原来的两个包允许旧安装离线启动，新包必须使用配套版本。"""
        if self.id in {"cpu", "gpu"} and not self.exe.is_file():
            legacy = self.exe.parent.parent / self.backend / "katago.exe"
            if legacy.is_file():
                return legacy
        return self.exe

    @property
    def runtime_model(self) -> Path:
        """旧版离线安装仍能启动；补齐新版模型后下次启动直接使用新版。"""
        if self.id == "cpu" and not self.model.exists():
            legacy = self.model.with_name(LEGACY_LITE_MODEL_NAME)
            if legacy.exists():
                return legacy
        return self.model


def lite_model() -> Path:
    folder = BASE_DIR / "engines/downloaded" if RELEASE.is_file() else DOWNLOADED_DIR
    return folder / LITE_MODEL_NAME


def engine_packages() -> dict[str, EnginePackage]:
    """保留旧包 ID。两套 OpenCL 共用程序，两个 Transformer 包共用同一份权重。"""
    eigen = engine_dir("eigen") / "katago.exe"
    opencl = engine_dir("opencl") / "katago.exe"
    transformer = DOWNLOADED_DIR / TRANSFORMER_MODEL_NAME
    return {
        "cpu": EnginePackage("cpu", "eigen", eigen, lite_model(), ("eigen-exe", "lite-model")),
        "gpu": EnginePackage(
            "gpu",
            "opencl",
            opencl,
            DOWNLOADED_DIR / STRONG_MODEL_NAME,
            ("opencl-exe", "strong-model"),
        ),
        "transformer": EnginePackage(
            "transformer", "opencl", opencl, transformer, ("opencl-exe", "transformer-model")
        ),
        "tensorrt": EnginePackage(
            "tensorrt",
            "tensorrt",
            engine_dir("tensorrt") / "katago.exe",
            transformer,
            ("tensorrt-exe", "transformer-model", "cuda-runtime", "tensorrt-libs"),
        ),
    }


PACKAGES = engine_packages()
ENGINE_PRIORITY = ("tensorrt", "transformer", "gpu", "cpu")


@dataclass(frozen=True)
class TimeSettings:
    """主时 + 读秒。默认：主时 30:00，读秒 60s ×3，用尽判负。"""

    main_seconds: int = 1800
    byo_seconds: int = 60
    byo_periods: int = 3

    @staticmethod
    def presets() -> dict[str, TimeSettings]:
        return {
            "standard": TimeSettings(),  # 30:00 + 60s×3
            "blitz": TimeSettings(300, 30, 3),  # 5:00 + 30s×3
            "long": TimeSettings(3600, 60, 5),  # 60:00 + 60s×5
            "free": TimeSettings(0, 0, 0),  # 不计时
        }


# ── AI 段级位（Human SL 作为等级参照，离线快速练习提供近似档位） ─────────────
# rank_* 是人类棋风目标，非中国考段认证；高段原始策略可能达不到目标棋力。
# 64 visits 仅让主网络判断何时停一手；落点始终按完整 humanPolicy 原概率采样，
# 不截取搜索候选、不改变温度、不混入主网络最优点，避免无依据改变等级。
DEFAULT_DIFFICULTY = "10k"
DIFFICULTY_PRESETS: dict[str, dict] = {
    rank: {"pick": "human", "profile": f"rank_{rank}", "visits": 64, "cpu_visits": 64}
    for rank in ("20k", "15k", "10k", "5k", "1k", "1d", "3d", "5d", "7d", "9d")
}
DIFFICULTY_PRESETS["max"] = {"pick": "best", "visits": 800, "cpu_visits": 160}
QUICK_RANKS = ("15k", "10k", "5k", "1k", "1d", "3d")
# 兼容旧 API 调用；旧档位没有可靠等级，统一迁移到明确的新策略。
DIFFICULTY_ALIASES = {"easy": "15k", "medium": "1d", "hard": "max"}


def normalize_difficulty(value: str) -> str:
    return DIFFICULTY_ALIASES.get(value, value)


def default_ai_style(*, human_installed: bool) -> str:
    """装有人类模型时优先用对应段级位的棋谱策略，显式选择仍由用户决定。"""
    return "human" if human_installed else "rank"


# AI 推荐 / 形势判断所用计算量（始终用当前可用最强引擎）
HINT_VISITS = 200
HINT_VISITS_CPU = 80
HINT_MOVE_COUNT = 5  # 推荐落点数量；合法候选不足时返回实际数量，不凑数
VARIATION_REPLIES = 20  # 变化图最多显示候选之后的 20 手
# 引擎配置的硬上限统一管理；推荐不修改模型，也不无限追加搜索。
ENGINE_MAX_VISITS = 100_000
HINT_FIRST_RESULT_SECONDS = 30.0  # 首批结果等待上限，含引擎启动/排队
HINT_IDLE_SECONDS = 15.0  # 已有结果后，仅在 visits 持续不增长时超时
HINT_REPORT_SECONDS = 0.25
TERRITORY_VISITS = 120
TERRITORY_VISITS_CPU = 60


def review_visits(*, is_gpu: bool) -> int:
    """整谱复盘逐局面预算跟随当前引擎最高难度，避免预置调整后两者脱节。"""
    return DIFFICULTY_PRESETS["max"]["visits" if is_gpu else "cpu_visits"]
