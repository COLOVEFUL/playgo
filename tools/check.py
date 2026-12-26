"""Windows 与 CI 共用的隔离回归入口，所有可写目录均在临时树中。"""

import os
import shutil
import subprocess
import sys
from pathlib import Path
from build_info import command, select_node
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]


def run(cwd, *args):
    print(f"\n[{cwd.name}] {subprocess.list2cmdline(args)}", flush=True)
    subprocess.run([*command(args[0]), *args[1:]], check=True, cwd=cwd)


def check(root):
    for name in ("backend", "frontend", "tools", "contracts", "openspec"):
        if (ROOT / name).exists():
            shutil.copytree(
                ROOT / name,
                root / name,
                ignore=shutil.ignore_patterns(
                    "node_modules",
                    "dist",
                    ".venv",
                    "__pycache__",
                    ".pytest_cache",
                    ".ruff_cache",
                    "engines",
                    "*.log",
                    ".vite",
                    "verification",
                ),
            )
    back, front = root / "backend", root / "frontend"
    for path in ROOT.glob("*.bat"):
        shutil.copy2(path, root)
    version = (ROOT / ".node-version").read_text().strip()
    actual = subprocess.check_output(["node", "-p", "process.versions.node"], text=True).strip()
    if actual != version:
        raise SystemExit(f"需要 Node {version}，当前为 {actual}")
    run(root, sys.executable, "-B", "tools/test_delivery.py")
    run(back, "uv", "sync", "--locked", "--group", "dev", "--python", "3.12")
    for step in (["ruff", "check", "."], ["ty", "check", "src"], ["pytest", "-q"]):
        run(back, "uv", "run", "--no-sync", *step)
    run(front, "npm", "ci", "--no-audit", "--no-fund")
    run(front, "npm", "run", "contracts:check")
    run(front, "npm", "test")
    run(front, "npm", "run", "build")
    run(
        back,
        "uv",
        "run",
        "--no-sync",
        "--with",
        "playwright==1.64.0",
        "playwright",
        "install",
        "chromium",
        "--only-shell",
    )
    run(front, "npm", "run", "test:recovery")
    run(root, "openspec", "validate", "--all", "--strict")


if __name__ == "__main__":
    select_node()
    os.environ["PYTHONUTF8"] = "1"
    os.environ.pop("PYTHONPATH", None)
    os.environ.pop("IFGO_HOME", None)
    os.environ.pop("PLAYGO_HOME", None)
    os.environ.pop("VITE_IFGO_BUILD", None)
    os.environ.pop("UV_PROJECT_ENVIRONMENT", None)
    with TemporaryDirectory(prefix="ifgo-check-") as work:
        check(Path(work))
