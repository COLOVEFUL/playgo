"""新建一个不可覆盖的 IfGo 版本目录。源文件有修改时仅生成候选包。"""

import argparse
import json
import os
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path

from build_info import ROOT, command, select_node, versions
from launch import SOURCE, inventory, sha, verify

CPU = "backend/engines/bundled/eigen-v1.19.0"
MODEL = "backend/engines/downloaded/g170e-b10c128.bin.gz"
RUNTIME = (
    "katago.exe",
    "analysis_example.cfg",
    "bz2.dll",
    "libcrypto-3-x64.dll",
    "libssl-3-x64.dll",
    "msvcp140_1.dll",
    "msvcp140_2.dll",
    "msvcp140_atomic_wait.dll",
    "msvcp140_codecvt_ids.dll",
    "msvcp140.dll",
    "vcruntime140_1.dll",
    "vcruntime140_threads.dll",
    "vcruntime140.dll",
    "z.dll",
    "zip.dll",
)
FILES = (
    "start.bat",
    "tools/launch.py",
    "LICENSE",
    "README.md",
    "README.zh-CN.md",
    "backend/pyproject.toml",
    "backend/uv.lock",
    "frontend/src/brand/ifgo.svg",
    "frontend/src/brand/ifgo-wordmark.svg",
    "docs/licenses/KATAGO-ENGINE-LICENSE.txt",
    "docs/licenses/KATAGO-NETWORK-LICENSE.txt",
    "docs/licenses/KATRAIN-LICENSE.txt",
    "docs/licenses/THIRD-PARTY-NOTICES.md",
)


def copy(name, target):
    src = ROOT / name
    if not src.is_file() or src.is_symlink() or not src.resolve().is_relative_to(ROOT):
        raise ValueError(f"缺少或无法确认来源 {name}")
    dest = target / name
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dest)
    if sha(src) != sha(dest):
        raise ValueError(f"复制校验失败 {name}")


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def build(destination):
    select_node()
    tools = versions()
    head = git("rev-parse", "HEAD")
    dirty = bool(git("status", "--porcelain", "--untracked-files=normal"))
    identity = {**SOURCE, "build": head[:10] + "-" + uuid.uuid4().hex[:12]}
    destination = destination.resolve()
    destination.mkdir(parents=True, exist_ok=True)
    name = ("candidate-" if dirty else "IfGo-") + identity["build"]
    result = destination / name
    with tempfile.TemporaryDirectory(dir=destination, prefix=".build-") as tmp:
        work = Path(tmp)
        stage = work / "app"
        for path in (*FILES, MODEL, *(CPU + "/" + name for name in RUNTIME)):
            copy(path, stage)
        if sha(stage / MODEL) != "1a8e05a4ea3fca20dab79410cbb566c760767fcdd2fa0b701cfe259a84cc8b04":
            raise ValueError(f"CPU 权重不符 {MODEL}")
        if (
            sha(stage / CPU / "katago.exe")
            != "d930bbe3d8eda74ce0d2cb60fd3c9298b9f2e5ff43efe4e80788f98df07e1d46"
        ):
            raise ValueError("CPU 程序版本不符 katago.exe")
        for source in (ROOT / "backend/src/ifgo").rglob("*.py"):
            copy(source.relative_to(ROOT), stage)
        front = work / "frontend"
        for name in FILES:
            if name.startswith("frontend/src/brand/"):
                copy(name, work)
        for name in (
            "index.html",
            "package.json",
            "package-lock.json",
            "tsconfig.json",
            "vite.config.ts",
        ):
            copy("frontend/" + name, work)
        for source in (ROOT / "frontend/src").rglob("*"):
            if source.suffix in {".css", ".ts", ".vue"}:
                copy(source.relative_to(ROOT), work)
        inputs = inventory(front)
        env = {**os.environ, "VITE_IFGO_BUILD": identity["build"]}
        for args in (["ci", "--no-audit", "--no-fund"], ["run", "build"]):
            subprocess.run([*command("npm"), *args], cwd=front, env=env, check=True)
        shutil.copyfile(front / "node_modules/vue/LICENSE", stage / "docs/licenses/VUE-LICENSE.txt")
        shutil.copytree(front / "dist", stage / "frontend/dist")
        (stage / "release.json").write_text(json.dumps(identity), "utf-8")
        manifest = {
            "identity": identity,
            "commit": head,
            "dirty": dirty,
            "format": 1,
            "tools": tools,
            "frontend_inputs": inputs,
            "files": inventory(stage),
        }
        (stage / "manifest.json").write_text(
            json.dumps(manifest, indent=2, sort_keys=True) + "\n", "utf-8"
        )
        verify(stage)
        if result.exists() or result.parent != destination:
            raise ValueError(f"不会覆盖 {result}")
        stage.rename(result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=ROOT / "dist-app")
    print(build(parser.parse_args().out))
