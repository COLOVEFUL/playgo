"""真实 CPU 发行包、临时棋谱和两个 Chromium 标签页。样本不含个人局面。"""

import argparse
import hashlib
import json
import math
import os
import platform
import shutil
import socket
import tempfile
import time
from pathlib import Path

from playwright.sync_api import sync_playwright
from rehearse import build, execute, service, verify, wait


def record(count):
    # 交替从顶部与底部填入连通的棋串，保留中间空带。
    steps = []
    for n in range(count):
        x, y = (n // 2) % 19, n // 38
        color = "BW"[n % 2]
        steps.append(f";{color}[{chr(97 + x)}{chr(97 + (18 - y if n % 2 else y))}]")
    return ("(;GM[1]SZ[19]KM[7.5]" + "".join(steps) + ")").encode()


def seed(path, n, model):
    path.write_bytes(record(n))
    best = {"point": 180, "winrate_black": 0.9, "score_lead_black": 12}
    cache = {
        "file": path.name,
        "record_version": hashlib.sha256(path.read_bytes()).hexdigest(),
        "model": model,
        "backend": "eigen",
        "pick_version": 2,
        "visits": 160,
        "record_size": path.stat().st_size,
        "record_mtime_ns": path.stat().st_mtime_ns,
        "opening": None,
        "perspective": "black",
        "positions": [
            {
                "n": i,
                "winrate_black": 0.45,
                "score_lead_black": 0,
                "best": best if i == 0 else None,
                "ownership": [0] * 361,
            }
            for i in range(n + 1)
        ],
    }
    path.with_suffix(".analysis.json").write_text(json.dumps(cache), "utf-8")


MOVE = """async ([headers,count])=>{
 const socket = new WebSocket(location.origin.replace("http:","ws:")+"/ws");
 const rows=[];
 try{
  let resolve, timer;
  const receive=() => new Promise((ok,fail)=>{
    resolve=ok; timer=setTimeout(()=>fail(Error('state timeout')),5000);
  });
  let next=receive();
  socket.onmessage=e=>{
    const j=JSON.parse(e.data);if (j.type==='state') {clearTimeout(timer);resolve(j);}
  };
  let s=await next;
  for(let n=0;n<count;n++){
   const point=(n%2 ? 18-Math.floor(n/38) : Math.floor(n/38))*19+Math.floor(n/2)%19;
   next=receive();
   const t=performance.now();
   const reply=fetch('/api/game/move',{method:'POST',headers,
     body:JSON.stringify({point,revision:s.session.revision})});
   s=await next;
   rows.push(performance.now()-t);
   if(!(await reply).ok||s.game.moves.length!==n+1||s.game.last_move!==point)throw Error("wrong move");
  }
  return rows;
 } finally {socket.close()}
}"""

HINT = r"""async ([version,offset,count,bg])=>{
 const rows=[];
 for(let n=offset;n<offset+count;n++){
   const c=new AbortController();
   const guard=setTimeout(()=>c.abort(),32000);
   try{
     if(bg){
       const snapshot=await (await fetch('/api/review/snapshot?file=background.sgf&record_version='+bg)).json();
       if(snapshot.job?.status!=='running') throw Error('background not active');
     }
     const t=performance.now();
     const response=await fetch('/api/review/hint/stream?file=sample.sgf&record_version='+version+'&moves='+n,{signal:c.signal});
     let text='';
     const reader=response.body.pipeThrough(new TextDecoderStream()).getReader();
     while(!text.includes('\n')) {
       const chunk=await reader.read();
       if(chunk.done) throw Error("empty stream");
       text+=chunk.value;
     }
     const data=JSON.parse(text.split('\n')[0]);
     if(!(data.visits>0) || !data.engine_id || data.record_version!==version || data.move_count!==n ||
         data.budget_visits!==100000 || data.ownership.length!==361) throw Error("invalid hint");
     rows.push(performance.now()-t);
   }finally{clearTimeout(guard);c.abort()}
 }
 return rows;
}"""

CATALOG = """async count=>{
 const frame=()=>new Promise(requestAnimationFrame);
 const rows=[];
 for(let i=0;i<count;i++){
   document.querySelector('#nav-desk').click();
   await frame();
   const t=performance.now();
   document.querySelector('#nav-records').click();
   do{
     await frame(); if(performance.now()-t>5000) throw Error('catalog timeout');
   }while(document.querySelectorAll('[data-f]:enabled').length!==30);
   rows.push(performance.now()-t);
 }
 document.querySelector('#nav-desk').click();
 return rows;
}"""

REVIEW = """async count=>{
 const rows={replay60:[],replay200:[],key60:[],key200:[]};
 const frame=()=>new Promise(requestAnimationFrame);
 for (let i=0;i<count;i++) for(const n of [200,60]){
    document.activeElement?.blur();
    const loaded=new Promise(ok=>window.addEventListener("review-loaded",ok,{once:true}));
    const t=performance.now();
    window.dispatchEvent(new CustomEvent('open-review',{detail:{file:'full'+n+'.sgf',moves:0}}));
    await Promise.race([loaded,new Promise((_,fail)=>setTimeout(()=>fail(Error('review timeout')),5000))]);
    document.dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowRight',bubbles:true}));
    await frame();
    if(document.querySelector('#rv-label').textContent!=='1 / '+n)throw Error('keyboard replay failed');
    rows['replay'+n].push(performance.now()-t);
    while(!document.querySelector('#rv-keys [data-n="1"]')){
      if(performance.now()-t>5000) throw Error('key move missing');
      await frame();
    }
    rows['key'+n].push(performance.now()-t);
 }
 return rows;
}"""


def verify_trace(page, call):
    """使用实际控件检查首报能与浏览器渲染关联。"""
    assert not call("diagnostics")["samples"]
    call("diagnostics", {"seconds": 60})
    page.click("#nav-play")
    with page.expect_response("**/api/diagnostics/render", timeout=40000) as response:
        page.click("#btn-hint")
    assert response.value.json() == {"ok": True}
    page.click("#btn-hint")
    page.click("#nav-desk")
    samples = call("diagnostics", {"seconds": 0})["samples"]
    rid = next(row["id"] for row in samples if row["event"] == "paint")
    steps = {row["event"]: row["ms"] for row in samples if row["id"] == rid}
    assert {"enqueue", "queue", "first", "accepted", "paint"} <= steps.keys()
    assert steps["paint"] >= steps["accepted"]
    print("通过诊断首报到页面关联", steps)


def measure(root, folder, env, port, opts, pw, save):
    records = Path(env["PLAYGO_HOME"]) / "records"
    records.mkdir(parents=True, exist_ok=True)
    base = record(200)
    for key in ["sample", "background"]:
        (records / (key + ".sgf")).write_bytes(base)
    stamp = verify(folder)
    headers = {
        "Content-Type": "application/json",
        "X-PlayGo-Build": stamp["build"] + "/" + str(stamp["protocol"]),
    }
    url = f"http://127.0.0.1:{port}"
    with service(folder, port, env) as call:
        desc = call()["engine"]["engine"]
        for n in (60, 200):
            seed(records / f"full{n}.sgf", n, desc["model"])
        browser = pw.chromium.launch(headless=True)
        ctx = browser.new_context(locale="zh-CN", viewport={"width": 1366, "height": 768})
        other = ctx.new_page()
        other.goto(url)
        page = ctx.new_page()
        page.goto(url)
        page.wait_for_selector("#card-records")
        page.set_default_timeout(15000)
        save(
            "setup",
            {
                "model": desc["model"],
                "version": desc["version"],
                "browser": browser.version,
                "backend": desc["backend"],
            },
        )
        try:
            n = opts.samples
            game = call("game/new", {"mode": "pvp", "size": 19, "time_preset": "free"})
            assert game["status"] == "playing"
            save("move_ws", page.evaluate(MOVE, [headers, 100 if n >= 30 else n]))
            v = call("records/sample.sgf")["record_version"]
            save("warmup", page.evaluate(HINT, [v, 0, 1, None]))
            save("first", page.evaluate(HINT, [v, 1, n, None]))
            bg = call("records/background.sgf")["record_version"]
            req = {"file": "background.sgf", "record_version": bg}
            job = call("review/analyze", req)
            assert job["kind"] == "job"
            path = "review/snapshot?file=background.sgf&record_version=" + bg
            wait(lambda: call(path)["job"]["status"] == "running")
            save("concurrent", page.evaluate(HINT, [v, 1, n, bg]))
            call("review/analyze", {**req, "action": "pause"})
            wait(lambda: call(path)["job"]["status"] in {"done", "paused"})
            call("records?meta=true&refresh=true")
            page.click("#nav-records")
            page.click('[data-f="full60.sgf"]')
            page.wait_for_selector("#screen-review.active #rv-keys [data-n='1']")
            for key, values in page.evaluate(REVIEW, n).items():
                save(key, values)
            page.click("#nav-desk")
            if n == 3:
                verify_trace(page, call)
            previous = 4
            for size in (
                [1000, 10000, 50000] if opts.stress else [1000, 10000] if n >= 30 else [100]
            ):
                for index in range(previous, size):
                    (records / f"r{index:05d}.sgf").write_bytes(base)
                previous = size
                t = time.perf_counter()
                first = call("records?meta=true&limit=30&refresh=true")
                states = []
                while len(states) < 100:
                    then = time.perf_counter()
                    call()
                    states.append((time.perf_counter() - then) * 1000)
                save(f"state{size}", states)

                def complete():
                    page = call("records?meta=true&limit=30")
                    return page["total"] == size and not page["scanning"]

                wait(complete, seconds=1200)
                save(
                    f"scan{size}",
                    {
                        "ms": round((time.perf_counter() - t) * 1000, 1),
                        "initial_rows": len(first["items"]),
                    },
                )
                save(f"catalog{size}", page.evaluate(CATALOG, n))
        finally:
            browser.close()


def run():
    parser = argparse.ArgumentParser()
    parser.add_argument("--samples", type=int, choices=(3, 30), default=30)
    parser.add_argument("--rounds", type=int, choices=(1, 2), default=2)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--stress", action="store_true")
    opts = parser.parse_args()
    if opts.output.exists():
        raise FileExistsError(opts.output)
    if shutil.disk_usage(tempfile.gettempdir()).free < 2**31:
        raise OSError("临时目录至少需要 2 GiB 可用空间")
    results = {
        "system": platform.platform(),
        "processor": platform.processor(),
        "rounds": [],
        "failed": 0,
    }

    def dump():
        opts.output.write_text(json.dumps(results, ensure_ascii=False, indent=1) + "\n", "utf-8")

    def save(name, value):
        if isinstance(value, list):
            value = {
                "p95": round(sorted(value)[math.ceil(len(value) * 0.95) - 1], 2),
                "ms": [round(v, 2) for v in value],
            }
        results["rounds"][-1][name] = value
        print(name, value.get("p95", value), flush=True)
        dump()

    with tempfile.TemporaryDirectory(prefix="playgo-bench-") as work, sync_playwright() as pw:
        root = Path(work)
        folder = build(root / "app")
        results["build"] = verify(folder)
        for i in range(opts.rounds):
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", 0))
                port = sock.getsockname()[1]
            env = {**os.environ, "PLAYGO_HOME": str(root / f"data{i}"), "PYTHONUTF8": "1"}
            execute(folder, port, env, "--prepare")
            results["rounds"].append({})
            try:
                measure(root, folder, env, port, opts, pw, save)
            except Exception:
                results["failed"] += 1
                dump()
                raise


if __name__ == "__main__":
    run()
