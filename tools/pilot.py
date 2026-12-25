"""在全新副本生成两种互斥生产包，在同一 Chromium 中运行右栏对照。"""

import argparse
import functools
import gzip
import http.server
import json
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path
from build_info import command, select_node

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
PILOT = ROOT / "tools/pilot"


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *_args):
        pass


def run(front, *cmd):
    subprocess.run([*command(cmd[0]), *cmd[1:]], cwd=front, check=True)


def build(root, variant, full):
    front = root / "frontend"
    shutil.copytree(
        ROOT / "frontend",
        front,
        ignore=shutil.ignore_patterns("dist", "node_modules", ".vite", "__pycache__"),
    )
    # 比较的是同一产品入口，计时夹具另建，不计入产品体积。
    run(front, "npm", "ci", "--no-audit", "--no-fund")
    view = front / "src/features/review"
    if variant == "native":
        (view / "SidebarPanel.vue").unlink()
        shutil.copyfile(PILOT / variant / "sidebar.ts", view / "sidebar.ts")
    run(front, "node", "node_modules/vue-tsc/bin/vue-tsc.js", "--noEmit")
    run(front, "node", "node_modules/vite/bin/vite.js", "build")
    sizes = {
        f.name: len(gzip.compress(f.read_bytes(), compresslevel=9, mtime=0))
        for f in (front / "dist").rglob("*.js")
    }
    if full:
        for name in ("backend", "contracts"):
            shutil.copytree(
                ROOT / name,
                root / name,
                ignore=shutil.ignore_patterns(
                    ".venv", "engines", "__pycache__", ".pytest_cache", ".ruff_cache"
                ),
            )
        run(front, "uv", "sync", "--project", "../backend", "--locked", "--python", "3.12")
        run(front, "npm", "test")
        run(front, "npm", "run", "test:recovery")
    shutil.copyfile(PILOT / "bench.js", front / "bench.js")
    (front / "index.html").write_text(
        """<!doctype html><meta charset="utf-8">
    <main style="width:min(100%,380px);margin:auto;overflow:auto;height:100vh">
    <div class="analysis-tools" id="rv-task"></div><section class="sec key-picks" id="rv-keys"></section>
    </main><script type="module" src="/bench.js"></script>""",
        "utf-8",
    )
    run(front, "node", "node_modules/vite/bin/vite.js", "build")
    return sizes, front / "dist"


def measure(browser, dist):
    handler = functools.partial(Quiet, directory=dist)
    with http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        page = browser.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.set_default_timeout(4000)
        page.goto(f"http://127.0.0.1:{server.server_port}")
        for w in (390, 768, 1366, 1920):
            page.set_viewport_size({"width": w, "height": 900})
            for lang in ("zh", "en"):
                page.evaluate("lang => mount(lang)", lang)
                expect(page.locator("[data-n]")).to_have_count(6)
                page.locator("#rv-only").press("Enter")
                page.evaluate("report('paused', 1)")
                page.locator("#rv-pause").press("Enter")
                page.evaluate("report('done', 2)")
                page.locator("#rv-analyze").press("Enter")
                page.evaluate("report('error', 3)")
                page.locator("#rv-analyze").press("Space")
                assert page.evaluate("actions.splice(0)") == [
                    "rv-only",
                    "rv-pause",
                    "rv-analyze",
                    "rv-analyze",
                ]
                assert page.evaluate("""() => {
                    const m=document.querySelector('main');
                    m.style.zoom='125%';
                    const ok=m.scrollWidth<=m.clientWidth+1;
                    m.style.zoom='';return ok;
                }""")
        page.evaluate("""() => { for(let i=0;i<50;i++) mount(i%2?'en':'zh') }""")
        page.locator('[data-n="14"]').focus()
        data = page.evaluate("sampleFrames()")
        assert page.evaluate("actions") == ["rv-only"] * 50
        assert not errors, errors
        page.close()
        server.shutdown()
        thread.join()
        return {**data, "p95": sorted(data["times"])[47]}


if __name__ == "__main__":
    select_node()
    parser = argparse.ArgumentParser()
    parser.add_argument("--full", action="store_true")
    parser.add_argument("--out", type=Path)
    opts = parser.parse_args()
    results = {}
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for name in ("native", "vue"):
            with tempfile.TemporaryDirectory(prefix="playgo-pilot-") as temp:
                files, folder = build(Path(temp), name, opts.full)
                results[name] = {
                    "js_gzip": files,
                    "browser": browser.version,
                    **measure(browser, folder),
                }
                print(name, results[name], flush=True)
        browser.close()
    if opts.out:
        opts.out.write_text(json.dumps(results, indent=2) + "\n", "utf-8")
