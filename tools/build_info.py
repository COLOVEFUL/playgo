"""构建清单中的工具链和可复验输入。"""

import base64
import hashlib
import os
import tarfile
import tempfile
import json
import platform
import shutil
import subprocess
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def command(program):
    path = shutil.which(program)
    if not path:
        raise SystemExit(f"找不到 {program}")
    # Windows 的 npm.cmd 优先调用自己目录的 node.exe，开发机有多份 Node 时需明确使用 PATH 版本。
    if program == "npm":
        cli = Path(path).parent / "node_modules/npm/bin/npm-cli.js"
        if cli.is_file():
            return [shutil.which("node"), str(cli)]
    return [path]


def select_node():
    """Windows x64 旧 Node 环境仅补一份构建用的可执行文件，不改全局 PATH。"""
    target = (ROOT / ".node-version").read_text("utf-8").strip()

    def actual():
        return subprocess.check_output(["node", "-p", "process.versions.node"], text=True).strip()

    if actual() == target:
        return
    if (
        target != "24.22.1"
        or platform.system() != "Windows"
        or platform.machine().lower() not in ("amd64", "x86_64")
    ):
        raise SystemExit(f"需要 Node {target}")
    folder = Path(os.environ["LOCALAPPDATA"]) / "PlayGo/tools" / target
    binary = folder / "node.exe"
    if not binary.exists():
        folder.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=folder) as d:
            subprocess.run(
                [*command("npm"), "pack", "--ignore-scripts", "--silent", "node-win-x64@" + target],
                cwd=d,
                check=True,
            )
            archive = next(Path(d).glob("*.tgz"))
            with archive.open("rb") as f:
                check = base64.b64encode(hashlib.file_digest(f, "sha512").digest()).decode()
            if (
                check
                != "qjmFamChlFqzmNg9F900T/wGYfNfjepf02rRdKrXa3J+RGityB8pmaXU7Kpe4ASzsyf9UT8FpWXvbGPNTfb5Yg=="
            ):
                raise SystemExit("Node 下载摘要不符")
            with tarfile.open(archive) as tar:
                with tar.extractfile("package/bin/node.exe") as src:
                    stage = Path(d) / "node.exe"
                    stage.write_bytes(src.read())
                    stage.replace(binary)
    os.environ["PATH"] = str(folder) + os.pathsep + os.environ["PATH"]
    if actual() != target:
        raise SystemExit("Node 版本未生效")


def versions():
    packages = json.loads((ROOT / "frontend/package-lock.json").read_text("utf-8"))["packages"]
    lock = tomllib.loads((ROOT / "backend/uv.lock").read_text("utf-8"))
    node = subprocess.check_output(["node", "-p", "process.versions.node"], text=True).strip()
    target = (ROOT / ".node-version").read_text("utf-8").strip()
    if node != target:
        raise SystemExit(f"需要 Node {target}，当前为 {node}")
    return {
        "node": node,
        "python": platform.python_version(),
        "uv": subprocess.check_output(["uv", "--version"], text=True).strip(),
        **{
            p["name"]: p["version"]
            for p in lock["package"]
            if p["name"] in ("fastapi", "pydantic", "uvicorn", "playgo-backend")
        },
        **{
            p: packages["node_modules/" + p]["version"]
            for p in ("vite", "typescript", "openapi-typescript", "vue", "vue-tsc")
        },
        "locks": {
            file: digest(ROOT / file) for file in ("frontend/package-lock.json", "backend/uv.lock")
        },
    }


if __name__ == "__main__":
    select_node()
    print(json.dumps(versions(), indent=2))
