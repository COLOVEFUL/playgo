"""在临时目录运行 IfGo 真实前后端，验证未完局保护。用 npm run test:recovery 启动。"""

# ruff: noqa: INP001

import copy
import hashlib
import json
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.parse import parse_qs, unquote, urlsplit

from playwright.sync_api import expect, sync_playwright

FRONTEND = Path(__file__).resolve().parents[1]


@contextmanager
def isolated_server(root):
    # 设置模块按源码位置定位棋谱、日志、引擎和前端，复制源码即可让所有写入离开工作区。
    package = root / "backend/src/ifgo"
    package.mkdir(parents=True)
    shutil.copytree((FRONTEND.parent / "backend/src/ifgo"), package, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__"))
    sys.path.insert(0, str(package.parent))
    from ifgo import settings  # noqa: PLC0415

    assert settings.PROJECT_DIR.resolve() == root
    subprocess.run(  # noqa: S603
        [shutil.which("npm"), "run", "build", "--", "--outDir", str(settings.FRONTEND_DIST)],
        cwd=FRONTEND,
        check=True,
    )
    from ifgo.__main__ import create_server  # noqa: PLC0415

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        url = f"http://127.0.0.1:{sock.getsockname()[1]}"
        server = create_server(sock.getsockname()[1], log_level="warning")
        worker = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        worker.start()
        try:
            deadline = time.monotonic() + 10
            while not server.started:
                assert worker.is_alive()
                assert time.monotonic() < deadline
                time.sleep(0.02)
            yield url, settings.RECORDS_DIR
        finally:
            server.should_exit = True
            worker.join(10)
            assert not worker.is_alive()


def menu(page, url):
    page.set_default_timeout(6000)
    page.goto(url, wait_until="networkidle")
    expect(page.locator("#btn-recheck")).to_be_visible()
    expect(page.locator('.navigation [aria-current="page"]')).to_have_id("nav-desk")


def brand_and_upgrade(browser, url):
    ctx = browser.new_context(locale="zh-CN", viewport={"width": 1366, "height": 768})
    page = ctx.new_page()
    page.add_init_script("""
      localStorage.setItem("playgo.lang", "en");
      localStorage.setItem("playgo.recent", "5");
      localStorage.setItem("playgo.replies", "20");
      localStorage.setItem("playgo.boardScale", "-2");
      localStorage.setItem("playgo.kit", JSON.stringify({surface:"paper",piece:"glass",signal:"old"}));
      localStorage.setItem("playgo.start.pvp", '{"size":9}');
      localStorage.setItem("playgo.start.ai", '{"size":13}');
      localStorage.setItem("playgo.other", "skip");
      localStorage.setItem("ifgo.recent", "2");
      sessionStorage.setItem("playgo.review", JSON.stringify({
        file:"a.sgf",black:"B",white:"W",moves:1,total:2,version:"abc"
      }));
    """)
    menu(page, url)
    expect(page).to_have_title("如弈 · IfGo")
    expect(page.locator("#nav-home")).to_have_accessible_name("IfGo · Home")
    assert page.evaluate("""() => [...document.querySelectorAll("#nav-home img")].every(
      e => e.complete && e.naturalWidth > 0)""")
    icon = page.locator('link[rel="icon"]').get_attribute("href")
    assert icon.startswith("/assets/ifgo-")
    assert "image/svg+xml" in ctx.request.get(url + icon).headers["content-type"]
    assert page.evaluate("""() => {
      const local = k => localStorage.getItem("ifgo." + k);
      return local("lang")==="en" && local("recent")==="2" && local("replies")==="20"
        && local("boardScale")==="-2" && JSON.parse(local("kit")).signal==="pine"
        && JSON.parse(local("start.ai")).size===13 && JSON.parse(local("start.pvp")).size===9
        && local("other")===null && JSON.parse(sessionStorage.getItem("ifgo.review")).moves===1;
    }""")
    for language, label in (("en", "IfGo · Home"), ("zh", "如弈 · IfGo · 回到棋桌")):
        if language == "zh":
            page.set_viewport_size({"width": 1366, "height": 768})
            page.click("#nav-lang")
            expect(page.locator("#nav-home .brand-zh")).to_be_visible()
        for width in (1366, 390, 351, 350, 320):
            page.set_viewport_size({"width": width, "height": 844})
            expect(page.locator("#nav-home")).to_have_accessible_name(label)
            expect(page.locator("#nav-home .badge")).to_be_in_viewport(ratio=1)
            expect(page.locator("#nav-exit")).to_be_in_viewport(ratio=1)
            assert page.locator("header").evaluate("h => h.scrollWidth === h.clientWidth")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.click("#nav-records")
        expect(page.locator("#lib-home")).to_be_visible()
        expect(page.locator("#nav-home .badge")).to_be_in_viewport(ratio=1)
        assert page.locator("header").evaluate("h => h.scrollWidth === h.clientWidth")
        page.click("#nav-home")
        expect(page.locator("#nav-desk")).to_have_attribute("aria-current", "page")
    page.evaluate("""() => {
      localStorage.removeItem("ifgo.boardScale");
      sessionStorage.removeItem("ifgo.review");
    }""")
    page.reload(wait_until="networkidle")
    expect(page.locator("#nav-home")).to_have_accessible_name("如弈 · IfGo · 回到棋桌")
    assert page.evaluate("localStorage.getItem('ifgo.boardScale')") is None
    assert page.evaluate("sessionStorage.getItem('ifgo.review')") is None
    restricted = ctx.new_page()
    restricted.add_init_script("""
      for (const k of ["localStorage", "sessionStorage"])
        Object.defineProperty(window, k, { get() { throw new Error("disabled") } });
    """)
    menu(restricted, url)
    ctx.close()
    print("通过：如弈标志、双语导航、旧偏好和游标接续、还原及存储禁用")


def recent_polling(ctx, url):
    page = ctx.new_page()
    page.clock.install()
    catalog = {
        "items": [{"file": "a.sgf", "black": "Black", "white": "White", "moves": 2}],
        "total": 37, "scanned": 37, "found": 37, "scanning": False, "revision": 1,
    }
    page.route("**/api/records?*", lambda route: route.fulfill(json=catalog))
    menu(page, url)
    recent = page.locator("#home-recent")
    row = recent.locator(".recent-game")
    row.focus()
    # 后台开始检查时仍返回上轮计数。等到下一次快速轮询，确保页面已处理这次响应。
    catalog["scanning"] = True
    with page.expect_response("**/api/records?*"):
        page.clock.fast_forward(4500)
    page.wait_for_event("request", predicate=lambda r: "/api/records?" in r.url, timeout=2000)
    expect(recent.locator("p")).to_have_count(0)
    expect(row).to_be_focused()
    catalog.update(scanned=30, total=30)
    expect(recent).to_contain_text("30/37")
    catalog.update(scanned=37, total=36, invalid=1, error=True)
    expect(recent).to_contain_text("已跳过 1 份")
    expect(recent).to_contain_text("索引保存失败")
    expect(recent).not_to_contain_text("37/37")
    page.close()
    print("通过：最近棋谱后台检查保持焦点，无闪烁，真实进度和告警可见")


def move_count(page, count):
    expect(page.locator("#screen-play.active")).to_be_visible()
    expect(page.locator("#movelist .n")).to_have_count(count)


def kit_and_library(ctx, url):
    page = ctx.new_page()
    menu(page, url)
    legacy = {"surface": "maple", "piece": "print", "signal": "old"}
    page.evaluate("kit => localStorage.setItem('ifgo.kit', JSON.stringify(kit))", legacy)
    page.reload(wait_until="networkidle")
    assert page.evaluate("JSON.parse(localStorage.getItem('ifgo.kit'))") == {
        **legacy, "signal": "pine",
    }
    page.click("#nav-kit")
    expect(page.locator(".kit-options.signal button")).to_have_count(4)
    expect(page.locator('[data-signal="old"]')).to_have_count(0)
    expect(page.locator('[data-signal="pine"]')).to_have_attribute("aria-pressed", "true")
    preview = page.locator("#kit-sample")
    image = preview.evaluate("el => el.toDataURL()")
    page.keyboard.down("g")
    assert preview.evaluate("el => el.toDataURL()") == image
    page.keyboard.up("g")
    for idx in range(4):
        page.click(f'[data-preset="{idx}"]')
    page.click('[data-piece="glass"]')
    page.click('[data-signal="pine"]')
    page.click("#kit-apply")
    page.reload(wait_until="networkidle")
    page.click("#nav-kit")
    for attr, value in (("surface", "paper"), ("piece", "glass"), ("signal", "pine")):
        expect(page.locator(f'[data-{attr}="{value}"]')).to_have_attribute("aria-pressed", "true")
    page.click("#kit-reset")
    page.keyboard.press("Escape")
    page.click("#card-pvp")
    page.click("#preset-small")
    expect(page.locator("#setup-board")).to_have_attribute("data-size", "9")
    page.keyboard.press("Escape")
    page.click("#nav-records")
    expect(page.locator("#lib-home")).to_be_visible()
    expect(page.locator("#card-pvp")).to_be_hidden()
    page.click("#lib-home")
    expect(page.locator("#card-pvp")).to_be_visible()
    page.set_viewport_size({"width": 390, "height": 844})
    page.click("#nav-kit")
    page.click('[data-layer-choice="signal"]')
    expect(page.locator(".kit-options.signal button:visible")).to_have_count(4)
    expect(page.locator('[data-signal="pine"]')).to_have_attribute("aria-pressed", "true")
    expect(page.locator('[data-signal="pine"]')).to_be_in_viewport()
    expect(page.locator("#kit-sample")).to_be_in_viewport()
    page.click("#kit-reset")
    page.click("#kit-apply")
    page.close()
    print("通过：棋具分项选择、持久化、取消、独立棋谱库和开局路数预览")


def board_box(page, selector):
    # 原谱先重绘，重下画布随后跟随原谱。等两层观察器和实际绘制完成。
    page.evaluate("""() => new Promise(resolve =>
        requestAnimationFrame(() => requestAnimationFrame(() => requestAnimationFrame(resolve))))""")
    box = page.locator(selector).bounding_box()
    assert box["width"] == box["height"] and box["width"] >= 240
    return box


def board_size(ctx, url):
    # 复用已有的非空正式局，不改变其他标签的界面和对局。
    page = ctx.new_page()
    menu(page, url)
    scale = page.locator("header .board-scale")
    expect(scale).to_be_hidden()
    page.click("#card-resume")
    move_count(page, 2)
    initial = ctx.request.get(url + "/api/state").json()
    board = "#play-canvas"
    auto = board_box(page, board)
    slider = scale.get_by_role("slider")
    reset = scale.locator('[data-scale="reset"]')
    expect(reset).to_be_disabled()
    scale.locator('[data-scale="less"]').click()
    assert board_box(page, board)["width"] < auto["width"]
    slider.press("Home")
    small = board_box(page, board)
    expect(scale.locator('[data-scale="less"]')).to_be_disabled()
    page.click("#nav-lang")
    expect(slider).to_have_accessible_name("Board size")
    assert board_box(page, board) == small
    page.reload(wait_until="networkidle")
    page.click("#card-resume")
    move_count(page, 2)
    assert board_box(page, board) == small
    page.set_viewport_size({"width": 390, "height": 844})
    toggle = scale.locator('[data-scale="toggle"]')
    toggle.click()
    narrow = board_box(page, board)
    assert narrow["width"] < small["width"]
    slider.press("End")
    expect(scale.locator('[data-scale="more"]')).to_be_disabled()
    large = board_box(page, board)
    assert narrow["width"] < large["width"] <= 390
    assert large["y"] + large["height"] <= page.locator("#screen-play .controls").bounding_box()["y"]
    assert page.locator("header").evaluate("h => h.scrollWidth === h.clientWidth")
    slider.press("Escape")
    expect(toggle).to_be_focused()
    expect(slider).to_be_hidden()
    expect(page.locator("#nav-exit")).to_have_accessible_name("Exit IfGo")
    page.click("#nav-exit")
    expect(page.locator("#exit-cancel")).to_be_focused()
    page.keyboard.press("Escape")
    expect(page.locator("#nav-exit")).to_be_focused()
    # 低高度横屏的自适应档也要能向两侧调整，棋钟不能把底边挤出视口。
    page.set_viewport_size({"width": 568, "height": 320})
    toggle.click()
    wide = board_box(page, board)
    assert wide["y"] + wide["height"] <= 320
    reset.click()
    normal = board_box(page, board)
    slider.press("Home")
    assert board_box(page, board)["width"] < normal["width"] < wide["width"]
    slider.press("End")
    slider.press("Escape")
    page.click("#nav-lang")
    page.set_viewport_size({"width": 1366, "height": 768})
    assert board_box(page, board)["width"] > auto["width"]
    reset.click()
    assert board_box(page, board) == auto
    assert page.evaluate("localStorage.getItem('ifgo.boardScale')") is None
    final = ctx.request.get(url + "/api/state").json()
    assert final["session"]["revision"] == initial["session"]["revision"]
    for field in ("id", "size", "moves", "to_play", "status"):
        assert final["game"][field] == initial["game"][field]
    page.close()
    print("通过：棋盘缩放、边界与还原、刷新及双语窄屏、棋局版本和着法保持")


def dialog_navigation(a):
    a.focus("#card-pvp")
    a.keyboard.press("Enter")
    a.wait_for_selector("#dlg-start")
    assert a.evaluate("document.activeElement.closest('#dialog') !== null")
    a.click("#preset-small")
    expect(a.locator("#seg-size .on")).to_have_attribute("data-v", "9")
    expect(a.locator("#seg-time .on")).to_have_attribute("data-v", "free")
    a.keyboard.press("Escape")
    expect(a.locator("#card-pvp")).to_be_focused()
    for w, h in [(1093, 614), (390, 844)]:
        a.set_viewport_size({"width": w, "height": h})
        a.click("#card-new")
        a.wait_for_selector("#dlg-start")
        assert visible_dialog_focus(a)
        a.keyboard.press("Escape")
        expect(a.locator("#card-new")).to_be_focused()
    a.set_viewport_size({"width": 1366, "height": 768})


def setup_choices(ctx, url):
    page = ctx.new_page()
    menu(page, url)
    page.click("#card-new")
    page.click('#seg-komi [data-v="0.5"]')
    page.click("#preset-small")
    expect(page.locator("#setup-board")).to_have_attribute("data-size", "9")
    expect(page.locator('#seg-komi [aria-pressed=true]')).to_have_attribute("data-v","0.5")
    expect(page.locator('#seg-time [aria-pressed=true]')).to_have_attribute("data-v","free")
    page.click('#seg-style [data-v="human"]')
    page.select_option("#in-difficulty","7d")
    expect(page.locator("#human-required")).to_be_visible()
    expect(page.locator("#dlg-start")).to_be_disabled()
    disabled_requests = []
    page.on("request", lambda req: disabled_requests.append(req.url) if req.url.endswith("/api/session/new") else None)
    page.locator("#dlg-start").dispatch_event("click")
    expect(page.locator("#human-required")).to_be_visible()
    assert not disabled_requests
    page.click('#seg-style [data-v="rank"]')
    expect(page.locator("#in-difficulty")).to_have_value("7d")
    expect(page.locator("#dlg-start")).to_be_disabled()
    expect(page.locator("#human-required")).to_be_hidden()
    page.select_option("#in-difficulty","10k")
    expect(page.locator("#dlg-start")).to_be_enabled()
    page.click("#dlg-cancel")
    page.click("#card-new")
    expect(page.locator("#preset-last")).to_be_disabled()
    assert not disabled_requests
    page.close()
    print("通过：开局预设、贴目、段位限制、模型缺失与草稿取消")


def two_tabs(ctx, url):
    a, b = ctx.new_page(), ctx.new_page()
    menu(a, url)
    dialog_navigation(a)
    a.click("#card-pvp")
    a.click('#seg-size [data-v="9"]')
    a.click('#seg-time [data-v="standard"]')
    a.click("#dlg-start")
    move_count(a, 0)
    # 每次重新挂载都应保持单一的棋盘、提示面板和操作处理器。
    sent=[]
    def watch(request):
        if request.method=="POST" and request.url.endswith("/api/game/move"):
            sent.append(request.url)
    a.on("request",watch)
    abandoned = []
    a.on("request", lambda req: abandoned.append(req.url) if req.url.endswith("/api/game/pass") else None)
    a.evaluate("""() => {
        window.oldGameButtons = ['card-pvp','btn-pass','btn-resign'].map(id=>document.getElementById(id));
    }""")
    for _ in range(6):
        a.click("#nav-lang")
        a.click("#nav-desk")
        a.click("#card-resume")
        expect(a.locator("#screen-play #play-canvas")).to_have_count(1)
        expect(a.locator("#screen-play .hint-panel")).to_have_count(1)
        expect(a.locator("#screen-review .variation-bar")).to_have_count(1)
    a.evaluate("oldGameButtons.forEach(button=>button.click())")
    expect(a.locator("#overlay")).not_to_have_class(re.compile("show"))
    a.click("#play-canvas")
    move_count(a, 1)
    assert len(sent)==1
    assert not abandoned, abandoned
    a.remove_listener("request",watch)
    print("通过：六轮组件换语言、棋桌往返后单次棋盘动作只发送一个命令")
    a.click("#btn-menu")
    a.click("#nav-records")
    expect(a.locator("#library-clock")).to_be_visible()
    a.click("#lib-home")
    menu(b, url)
    b.click("#card-resume")
    move_count(b, 1)
    original = ctx.request.get(url + "/api/state").json()["game"]
    a.click("#card-pvp")
    a.click('#seg-size [data-v="13"]')
    a.click("#preset-last")
    expect(a.locator("#seg-size .on")).to_have_attribute("data-v", "9")
    a.click("#dlg-start")
    expect(a.locator("#guard-return")).to_be_focused()
    a.click("#guard-secondary")
    expect(a.locator("#guard-cancel")).to_be_focused()
    assert ctx.request.get(url + "/api/state").json()["game"]["id"] == original["id"]
    b.click("#btn-pass")
    move_count(b, 2)
    a.click("#guard-confirm")
    expect(a.locator("#toast")).to_contain_text("已变化")
    expect(a.locator("#dlg-cancel")).to_be_focused()
    now = ctx.request.get(url + "/api/state").json()["game"]
    assert now["id"] == original["id"]
    assert len(now["moves"]) == 2
    a.click("#dlg-cancel")
    a.click("#card-pvp")
    a.click("#dlg-start")
    expect(a.locator("#guard-return")).to_be_focused()
    a.keyboard.press("Escape")
    expect(a.locator("#dlg-cancel")).to_be_focused()
    assert visible_dialog_focus(a)
    a.click("#dlg-start")
    a.dblclick("#guard-secondary")
    assert ctx.request.get(url + "/api/state").json()["game"]["id"] == original["id"]
    a.close()
    print("通过：双标签冲突、默认焦点、二次确认与连点保护")
    return b


def visible_dialog_focus(page):
    return page.evaluate("""() => {
        const dialog = document.querySelector('#dialog');
        const focus = document.activeElement;
        const box = dialog.getBoundingClientRect();
        const rect = focus.getBoundingClientRect();
        return dialog.contains(focus) && rect.top >= box.top && rect.bottom <= box.bottom;
    }""")


def save_retry(page, folder):
    save = folder / ".unfinished.json"
    previous = save.read_bytes()
    barrier = folder / ".unfinished.json.tmp"
    barrier.mkdir()
    try:
        page.evaluate("""() => {
            const send=window.fetch;
            window.awayRequests=0;
            window.fetch=async (path,init)=>{
                if(path==='/api/game/suspend' && ++window.awayRequests===1)
                    await new Promise(done=>window.finishAway=done);
                return send(path,init);
            };
        }""")
        page.click("#btn-suspend")
        page.wait_for_function("!!window.finishAway")
        page.click("#nav-lang")
        expect(page.locator("#btn-suspend")).to_be_disabled()
        page.evaluate("document.getElementById('btn-suspend').click()")
        page.click("#nav-lang")
        expect(page.locator("#btn-suspend")).to_be_disabled()
        assert page.evaluate("awayRequests") == 1
        page.evaluate("finishAway()")
        expect(page.locator("#btn-suspend")).to_be_enabled()
        assert page.evaluate("awayRequests") == 1
        expect(page.locator("#toast")).to_contain_text("未能保存")
        page.click("#btn-undo")
        move_count(page, 1)
        expect(page.locator("#retry-save")).to_be_visible()
        assert save.read_bytes() == previous
    finally:
        barrier.rmdir()
    page.click("#retry-save")
    expect(page.locator("#save-notice")).to_be_hidden()
    assert len(json.loads(save.read_bytes())["moves"]) == 1
    page.click("#btn-suspend")
    expect(page.locator("#card-paused")).to_be_visible()
    page.evaluate("""() => {
        const send = window.fetch;
        window.restoreCount=0;
        window.fetch = async (path,init) => {
            if(path==='/api/game/restore'){
                ++window.restoreCount;
                await new Promise(done=>window.resumeRequest=done);
            }
            return send(path,init);
        };
    }""")
    page.click("#nav-play")
    page.wait_for_function("!!window.resumeRequest")
    expect(page.locator("#card-paused")).to_be_disabled()
    page.evaluate("document.getElementById('card-paused').click()")
    assert page.evaluate("restoreCount") == 1
    page.evaluate("resumeRequest()")
    move_count(page, 1)
    print("通过：写入故障、自动保存告警、重试与继续")


def ordered_update(ctx, url, *, legacy):
    state = ctx.request.get(url + "/api/state").json()
    page = ctx.new_page()
    sockets, held, sent = [], [], []
    active = copy.deepcopy(state)
    if legacy:
        active.pop("session")

    # Playwright 需要可设置属性的 Python 回调，不能直接使用 list.append。
    def remember_socket(socket):
        sockets.append(socket)

    def hold_response(route):
        held.append(route)

    page.route_web_socket("**/ws", remember_socket)
    page.route("**/api/state", lambda route: route.fulfill(json=active))
    page.on(
        "request",
        lambda req: sent.append(req.url) if req.method == "POST" else None,
    )
    menu(page, url)
    page.click("#card-resume")
    page.route("**/api/state", hold_response, times=1)
    with page.expect_request("**/api/state"):
        page.click("#btn-menu")
    page.wait_for_function("() => document.querySelector('#screen-menu.active') !== null")
    assert len(held) == 1
    # 等待旧查询确实渲染了引擎栏，避免在响应消费前断言钟面。
    active["engine"]["engine"] = {"version": "delayed", "backend": "eigen", "model": "test"}
    active["engine"]["available"] = True
    if legacy:
        # 新状态已通过 WS 发出，但之前的空盘查询尚未返回。
        active["game"]["names"]["black"] = "Newer WS"
        sockets[0].send(json.dumps({"type": "state", "game": active["game"]}))
        expect(page.locator("#card-resume")).to_contain_text("Newer WS")
        held[0].fulfill(json={**active, "game": None})
        expect(page.locator(".eng-line")).to_contain_text("delayed")
        # 即使额外的旧服务查询也返回空盘，仍不得发出开局请求。
        active["game"] = None
        page.click("#card-pvp")
        page.click("#dlg-start")
        expect(page.locator("#toast")).to_contain_text("旧版服务")
        expect(page.locator("#card-resume")).to_be_visible()
        assert not sent
    else:
        clocks = copy.deepcopy(active["game"]["clocks"])
        clocks["2"]["display"] = 1617
        sockets[0].send(
            json.dumps(
                {
                    "type": "clocks",
                    "instance_id":active["instance_id"],
                    "state_seq":active["state_seq"]+1,
                    "clocks": clocks,
                    "revision": active["session"]["revision"],
                    "to_play": 2,
                    "status": "playing",
                }
            )
        )
        expect(page.locator(".resume-time")).to_contain_text("26:57")
        held[0].fulfill(json=active)
        expect(page.locator(".eng-line")).to_contain_text("delayed")
        expect(page.locator(".resume-time")).to_contain_text("26:57")
    page.close()
    print("通过：旧服务拦截" if legacy else "通过：菜单时钟乱序")


def recover_missing_state(ctx, url):
    """页面只读补齐缺口，晚到请求和上一连接不能覆盖新状态。"""
    view = ctx.request.get(url + "/api/state").json()
    page = ctx.new_page()
    sockets, posts = [], []
    page.route_web_socket("**/ws", lambda ws: sockets.append(ws))
    page.route("**/api/state", lambda route: route.fulfill(json=view))
    page.on("request", lambda req: posts.append(req.url) if req.method == "POST" else None)
    menu(page, url)

    def state(seq, name, instance=None):
        result = copy.deepcopy(view)
        result.update(state_seq=seq, instance_id=instance or view["instance_id"])
        result["game"]["names"]["black"] = name
        return result

    n = view["state_seq"]
    page.route("**/api/state", lambda route: route.fulfill(json=state(n + 3, "Recovered")), times=1)
    clock = {
        "type": "clocks",
        "instance_id": view["instance_id"],
        "state_seq": n + 3,
        "revision": view["session"]["revision"],
        "clocks": view["game"]["clocks"],
        "to_play": 2,
        "status": "playing",
    }
    with page.expect_response("**/api/state"):
        sockets[0].send(json.dumps(clock))
    card = page.locator("#card-resume")
    expect(card).to_contain_text("Recovered")
    sockets[0].send(json.dumps({"type": "state", **state(n + 2, "Late")}))
    page.evaluate("()=>new Promise(requestAnimationFrame)")
    expect(card).to_contain_text("Recovered")
    sockets[0].close()
    deadline = time.monotonic() + 5
    while len(sockets) < 2 and time.monotonic() < deadline:
        page.wait_for_timeout(40)
    assert len(sockets) == 2
    sockets[1].send(json.dumps({"type": "state", **state(0, "Restarted", "other")}))
    expect(card).to_contain_text("Restarted")
    sockets[1].send(json.dumps({"type": "state", **state(n + 5, "Obsolete")}))
    page.evaluate("()=>new Promise(requestAnimationFrame)")
    expect(card).to_contain_text("Restarted")
    assert not posts
    page.close()
    print("通过：时钟缺口只读重同步，换实例拒绝旧状态")


def analysis_accuracy(ctx, url):
    view = ctx.request.get(url + "/api/state").json()
    page = ctx.new_page()
    sockets = []

    def connect(ws):
        sockets.append(ws)

    page.route_web_socket("**/ws", connect)
    page.route("**/api/state", lambda route: route.fulfill(json=view))
    page.route(
        "**/api/game/territory*",
        lambda route: route.fulfill(
            json={
                "move_count": 1,
                "visits": 120, "engine_id":"test",
                "winrate_black": 0.625,
                "score_lead_black": 2,
                "ownership": [0] * 81,
            }
        ),
    )
    menu(page, url)
    page.click("#card-resume")
    expect(page.locator("#trend-panel")).to_be_hidden()
    expect(page.locator("#wr-lead")).to_have_text("本手未分析")
    expect(page.locator("#wr-b")).to_have_text("—")
    expect(page.locator('.navigation [aria-current="page"]')).to_have_id("nav-play")
    page.click("#btn-terr")
    expect(page.locator("#btn-terr.on")).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#wr-b")).to_have_text("62.5%")
    expect(page.locator("#wr-w")).to_have_text("37.5%")
    expect(page.locator(".wr-bar")).to_be_visible()
    page.click("#btn-terr")
    expect(page.locator("#btn-terr:not(.on)")).to_have_attribute("aria-pressed", "false")
    # 在后续分析尚未到达时切换语言，已显示的候选和上手应立即重绘。
    page.evaluate(r"""() => {
      const fetchOriginal = window.fetch;
      window.fetch = (path, init) => {
        if (path.startsWith('/api/game/hint/stream')) {
          const data = {move_count:1, to_play:2, visits:900, engine_id:"test",thinking:true, stop_reason:null, pass_winrate_black:null, pass_score_lead_black:null, ownership:Array(81).fill(0), budget_visits:1000,
            winrate_black:0.77, score_lead_black:3, recommend_pass:false, ai_visits:1,
            moves:[{point:0, order:0, winrate_black:0.72, score_lead_black:2}]};
          return Promise.resolve(new Response(new ReadableStream({start(c) {
            c.enqueue(new TextEncoder().encode(JSON.stringify(data)+'\n'));
            init.signal.addEventListener('abort', () => c.close());
          }})));
        }
        if (path.includes('previous=true')) return Promise.resolve(Response.json(null));
        return fetchOriginal(path, init);
      }
    }""")
    page.click("#btn-hint")
    expect(page.locator("#hint-sec .hint-row:visible")).to_have_count(1)
    page.click("#nav-lang")
    expect(page.locator("#hint-sec .hint-row:visible")).to_have_count(1)
    expect(page.locator("#hint-sec .previous-row")).to_contain_text("Black")
    page.click("#nav-lang")
    page.click("#btn-hint")
    page.locator("#wr-cv").evaluate("""canvas => {
        const b = canvas.getBoundingClientRect();
        canvas.dispatchEvent(new PointerEvent('pointermove',{clientX:b.x + b.width*0.96}));
    }""")
    expect(page.locator("#wr-cv")).to_have_attribute("title",re.compile(".+"))
    game = view["game"]
    game["moves"].append({"n": 2, "point": None, "color": 2, "captured": [], "clock_left": 90})
    game.update(to_play=1, last_move=None)

    def send():
        view["state_seq"]+=1
        sockets[0].send(json.dumps({"type": "state", **view}))

    send()
    expect(page.locator("#wr-b")).to_have_text("—")
    expect(page.locator(".wr-bar")).to_be_hidden()
    expect(page.locator("#wr-cv")).to_have_attribute("title", "")
    expect(page.locator("#wr-lead")).to_have_text("本手未分析")
    game.update(
        status="scoring",
        komi=7.5,
        score_preview={
            "black_area": 184,
            "white_area": 184.5,
            "margin": 0.5,
            "winner": 2,
            "ownership": [0] * 81,
        },
    )
    send()
    expect(page.locator("#score-panel")).to_contain_text("白胜 0.5 目")
    expect(page.locator("#score-panel")).to_contain_text("177")
    game.update(status="ended", result={"winner": 2, "margin": 0.5, "reason": "score","sgf_result":"W+0.5"})
    send()
    expect(page.locator("#overlay")).to_contain_text("白胜 0.5 目")
    expect(page.locator("#overlay")).to_contain_text("184.5")
    page.close()
    print("通过：未分析、换手清空、盘面贴目与半目终局")


def protected_game(ctx, url, folder):
    state = ctx.request.get(url + "/api/state").json()
    game = state["game"]
    saved = json.loads((folder / ".unfinished.json").read_bytes())
    assert saved["id"] == game["id"]
    return state["session"]["revision"], game["moves"], saved


def assert_game_preserved(before, after):
    """正式局仍在主时中。允许周期保存，只允许走时一方按实际间隔扣时。"""
    assert before[:2] == after[:2]
    old, new = copy.deepcopy(before[2]), copy.deepcopy(after[2])
    if old == new:
        return
    elapsed = (
        datetime.fromisoformat(new.pop("saved_at")) - datetime.fromisoformat(old.pop("saved_at"))
    ).total_seconds()
    assert elapsed >= 0
    index = old["turn"] - 1
    assert old["status"] == "playing"
    assert not old["clocks"][index]["in_byo"]
    used = old["clocks"][index].pop("main") - new["clocks"][index].pop("main")
    assert used >= 0
    assert abs(used - elapsed) < 0.25
    assert old == new


def open_quick_record(ctx, url):
    def stream(route):
        n = int(parse_qs(urlsplit(route.request.url).query)["moves"][0])
        hint = {
            "record_version":parse_qs(urlsplit(route.request.url).query)["record_version"][0],
            "move_count": n,
            "to_play": 2 if n else 1,
            "winrate_black": 0.5,
            "score_lead_black": 0,
            "visits": 80,
            "budget_visits": 100000,
            "ai_visits": 160,
            "engine_id":"test", "thinking": False,"pass_winrate_black":None,"pass_score_lead_black":None,"stop_reason":"visits","ownership":[0]*81,
            "recommend_pass": False,
            "moves": [{"point": 0, "order": 0, "winrate_black": 0.6, "score_lead_black": 3}],
        }
        route.fulfill(content_type="application/x-ndjson", body=(json.dumps(hint) + "\n") * 2)

    page = ctx.new_page()
    page.route("**/api/review/hint/stream*", stream)
    page.route(
        "**/api/review/analyze", lambda r: r.fulfill(json={"kind": "idle", "status": "paused"})
    )
    menu(page, url)
    page.click("#card-records")
    page.click('[data-f="quick.sgf"]')
    page.click("#rv-home")
    expect(page.locator("#rv-label")).to_have_text("0 / 1")
    return page


def request_quick(page, n, version, status=200):
    with page.expect_response(re.compile(r"/api/review/hint\?")) as reply:
        page.click("#rv-hint")
    assert reply.value.status == status
    assert parse_qs(urlsplit(reply.value.url).query) == {
        "file": ["quick.sgf"],
        "moves": [str(n)],
        "record_version": [version],
    }
    data = reply.value.json()
    if status == 200:
        assert data["record_version"] == version
    else:
        assert data["detail"]["code"] == "record.stale"


def check_old_review(page, row, version):
    request_quick(page, 1, version, 409)
    notice = page.locator("#rv-quick-notice")
    expect(notice).to_be_visible()
    expect(notice).to_contain_text("重新打开棋谱")
    for language in ("zh", "en"):
        if language == "en":
            page.click("#nav-lang")
            expect(notice).to_contain_text("Reopen")
        expect(page.locator("#rv-label")).to_have_text("0 / 1")
        expect(row).to_contain_text("D6")
        expect(row).to_have_attribute("data-grade", "")
        for cell in (".hint-rate", ".hint-grade", ".hint-delta"):
            expect(row.locator(cell)).to_have_text("—")
    page.click("#nav-lang")
    page.click("#rv-next")
    expect(page.locator("#rv-label")).to_have_text("1 / 1")
    expect(row).to_be_hidden()


def quick_hint_versions(ctx, url, folder):
    """同一临时服务打开两版棋谱。快搜经过真实 HTTP，固定主推荐与独立补算的数值。"""
    from ifgo import main, settings  # noqa: PLC0415
    from ifgo.katago import Analysis, KataGoEngine  # noqa: PLC0415

    assert folder == settings.RECORDS_DIR
    path = folder / "quick.sgf"
    calls = []

    async def analyze(moves, **kwargs):
        point = moves[0][1] if moves else None
        calls.append(point)
        return Analysis(kwargs["to_move"], {30: 0.71, 40: 0.42, None: 0.53}[point], 2, [0.0] * 81)

    first, second = b"(;SZ[9]KM[6.5];B[dd])", b"(;SZ[9]KM[6.5];B[ee])"
    va, vb = (hashlib.sha256(raw).hexdigest() for raw in (first, second))
    before = protected_game(ctx, url, folder)
    pkg = settings.PACKAGES["cpu"]
    engine = KataGoEngine(pkg.exe, pkg.model, pkg.backend)
    engine.ready = True
    with (
        patch.object(main.state.engine, "engine", engine),
        patch.object(engine, "analyze", analyze),
    ):
        path.write_bytes(first)
        ctx.request.get(url + "/api/records?meta=true&refresh=true")
        a = open_quick_record(ctx, url)
        request_quick(a, 1, va)
        old_row = a.locator(".review-live .played-row")
        expect(old_row).to_contain_text("D6")
        expect(old_row).to_contain_text("71.0%")
        expect(old_row).to_have_attribute("data-grade", "slow")
        a.click("#rv-hint")
        assert path.read_bytes() == first
        path.write_bytes(second)
        b = open_quick_record(ctx, url)
        request_quick(b, 1, vb)
        new_row = b.locator(".review-live .played-row")
        expect(new_row).to_contain_text("E5")
        expect(new_row).to_contain_text("42.0%")
        expect(new_row).to_have_attribute("data-grade", "bad")

        check_old_review(a, old_row, va)
        expect(new_row).to_contain_text("42.0%")
        a.close()
        b.close()

        # 新页面没有第 0 手的历史，谱尾只需一次 N−1 补算。
        last = open_quick_record(ctx, url)
        last.click("#rv-next")
        request_quick(last, 0, vb)
        expect(last.locator(".review-live .previous-row .hint-delta")).to_have_text("−3.0")
        expect(last.locator(".review-live .played-row")).to_be_hidden()
        last.close()
        assert calls == [30, 40, None]
        assert path.read_bytes() == second
        assert_game_preserved(before, protected_game(ctx, url, folder))
    print("通过：原谱快搜双页换谱、两处补算、双语拒收、回放和后台棋保护")


def practice_cache(record, total, picks, *, rates=None, model="test", size=9):
    version = hashlib.sha256(record.read_bytes()).hexdigest()
    positions = [
        {
            "n": i,
            "winrate_black": (rates or {}).get(i, 0.5),
            "score_lead_black": 0,
            "ownership": [0] * (size * size),
            "best": picks.get(i + 1),
        }
        for i in range(total + 1)
    ]
    cache = record.with_suffix(".analysis.json")
    cache.write_text(
        json.dumps(
            {
                "file": record.name,
                "record_version": version,
                "opening": None,
                "visits": 160,
                "model": model,
                "backend": "eigen",
                "pick_version": 2,
                "perspective": "black",
                "positions": positions,
            }
        ),
        encoding="utf-8",
    )
    return cache


def stale_reports(ctx, url, folder):
    record = folder / "stream.sgf"
    record.write_bytes(b"(;SZ[9];B[dd];W[ee])")
    version = hashlib.sha256(record.read_bytes()).hexdigest()
    ctx.request.get(url + "/api/records?meta=true&refresh=true")
    for error in ["record.stale", "engine.exited"]:
        page = ctx.new_page()
        page.route(
            "**/api/review/analyze", lambda x: x.fulfill(json={"kind": "idle", "status": "paused"})
        )
        menu(page, url)
        page.click("#card-records")
        page.click('[data-f="stream.sgf"]')
        page.click("#rv-home")
        page.click("#rv-next")
        page.evaluate(
            r"""version=>{
          const f=window.fetch; window.q={};
          window.fetch=(p,i)=>{
            const row={record_version:version,move_count:1,to_play:2,winrate_black:.55,score_lead_black:2,
              visits:900,budget_visits:100000,engine_id:"test",thinking:true,stop_reason:null,pass_winrate_black:null,pass_score_lead_black:null,ai_visits:160,recommend_pass:false,ownership:Array(81).fill(.5),
              moves:[{point:30,order:0,winrate_black:.75,score_lead_black:2}]};
            if(p.startsWith('/api/review/hint/stream'))return Promise.resolve(new Response(new ReadableStream({
             start(c){ const emit=x=>c.enqueue(new TextEncoder().encode(JSON.stringify(x)+'\n'));emit(row);
               window.fail=e=>{emit({error:{code:e,args:{}}});c.close()}; }
            })));
            if(p.startsWith('/api/review/hint?'))return new Promise(ok=>{
              const n=Number(new URL(p,location.href).searchParams.get('moves'));
              q[n]={signal:i.signal,finish:()=>ok(Response.json({...row,move_count:n,to_play:1,winrate_black:.85}))};
            });
            return f(p,i);
          }
        }""",
            version,
        )
        page.click("#rv-hint")
        page.wait_for_function("() => q[0] && q[2]")
        page.evaluate("e=>window.fail(e)", error)
        page.wait_for_function("() => q[0].signal.aborted && q[2].signal.aborted")
        page.evaluate("()=>{q[0].finish();q[2].finish()}")
        page.evaluate("()=>new Promise(ok=>requestAnimationFrame(()=>requestAnimationFrame(ok)))")
        expect(page.locator(".review-live .hint-row:visible")).to_have_count(0)
        page.close()
    print("通过：双向补算在推荐失效时同步撤销，错谱和切引擎不回写")


def review_late_control(ctx, url, folder):
    """另一页更新任务后，较早的控制请求无论成功还是失败都不能回写。"""
    record = folder / "late-control.sgf"
    record.write_bytes(b"(;SZ[9];B[aa];W[])")
    version = hashlib.sha256(record.read_bytes()).hexdigest()
    ctx.request.get(url + "/api/records?meta=true&refresh=true")
    a = {
        "job_id": "a",
        "file": record.name,
        "record_version": version,
        "seq": 1,
        "total": 3,
        "progress": 0,
        "status": "running",
    }
    b = {**a, "job_id": "b", "status": "paused"}
    for failure in ("abort", "503", "success"):
        page = ctx.new_page()
        sockets, held = [], []
        page.route_web_socket("**/ws", lambda ws: sockets.append(ws))

        def control(route):
            if route.request.post_data_json["action"] == "pause":
                held.append(route)
            else:
                route.fulfill(json={"kind": "job", "job": a})

        page.route("**/api/review/analyze", control)
        page.route(
            "**/api/review/snapshot?*", lambda route: route.fulfill(json={"kind": "job", "job": b})
        )
        menu(page, url)
        page.click("#card-records")
        with page.expect_response("**/api/review/analyze"):
            page.click('[data-f="late-control.sgf"]')
        status = page.locator("#rv-analysis-status")
        expect(status).to_have_attribute("data-state", "running")
        with page.expect_request("**/api/review/analyze"):
            page.click("#rv-pause")
        sockets[-1].send(json.dumps({"type": "review_status", "job": b}))
        expect(status).to_have_attribute("data-state", "paused")
        assert len(held) == 1
        if failure == "abort":
            with page.expect_event(
                "requestfailed", predicate=lambda req: req.url.endswith("/api/review/analyze")
            ):
                held[0].abort("failed")
        elif failure == "503":
            with page.expect_response("**/api/review/analyze"):
                held[0].fulfill(status=503, json={"detail": {"code": "engine.exited", "args": {}}})
        else:
            with page.expect_response("**/api/review/analyze"):
                held[0].fulfill(json={"kind": "job", "job": {**a, "seq": 2, "status": "paused"}})
        page.evaluate(
            "() => new Promise(ok => requestAnimationFrame(() => requestAnimationFrame(ok)))"
        )
        expect(status).to_have_attribute("data-state", "paused")
        expect(page.locator("#rv-pause")).to_be_visible()
        with page.expect_response("**/api/review/snapshot?*"):
            sockets[-1].send(json.dumps({"type": "review_status", "job": a}))
        expect(status).to_have_attribute("data-state", "paused")
        page.close()
    print("通过：旧控制请求的断网、503 和成功回包均不覆盖新作业的暂停状态")


def review_reject_bad_cache(ctx,url,folder):
    record=folder/"malformed.sgf"
    record.write_bytes(b"(;SZ[9];B[aa];W[])")
    cache=practice_cache(record,2,{})
    ctx.request.get(url+"/api/records?meta=true&refresh=true")
    detail=ctx.request.get(url+"/api/records/"+record.name).json()
    page=ctx.new_page()
    page.route("**/api/review/analyze", lambda route:route.fulfill(status=503,json={"detail":{"code":"engine.not_ready","args":{}}}))
    page.route("**/api/records/malformed.sgf",lambda route:route.fulfill(json=detail))
    menu(page,url)
    for value in (1.23,None,0):
        detail["analysis"]["positions"][0]["winrate_black"]=value
        page.click("#nav-records")
        with page.expect_request("**/api/review/analyze"):
            page.click('[data-f="malformed.sgf"]')
        page.click("#rv-home")
        info=page.locator("#rv-moveinfo")
        if value==0:
            expect(info).to_contain_text("0.0%")
        else:
            expect(info).not_to_contain_text("%")
        page.click("#rv-next")
        expect(page.locator("#rv-label")).to_have_text("1 / 2")
    page.close()
    record.unlink()
    cache.unlink()
    print("通过：初次打开复盘拒绝越界或空胜率，保留合法零值和回放")


def review_windows_cache(ctx, url, folder):
    """同一库内路径的 Windows 旧缓存，经真实自动检查和终态重载仍可选题。"""
    from ifgo import main, settings
    from ifgo.katago import KataGoEngine

    record = folder / "imported/windows.sgf"
    record.parent.mkdir(exist_ok=True)
    record.write_bytes(b"(;SZ[9]KM[6.5];B[aa];W[])")
    pkg = settings.PACKAGES["cpu"]
    engine = KataGoEngine(pkg.exe, pkg.model, pkg.backend)
    engine.ready = True
    cache = practice_cache(
        record,
        2,
        {
            1: {"point": 40, "winrate_black": 0.91, "score_lead_black": 9},
        },
        rates={0: 0.23, 1: 0.23},
        model=pkg.model.name,
    )
    stored = json.loads(cache.read_bytes())
    stored.update(
        file=r"imported\windows.sgf",
        record_size=record.stat().st_size,
        record_mtime_ns=record.stat().st_mtime_ns,
    )
    raw = json.dumps(stored).encode()
    cache.write_bytes(raw)
    calls = []

    async def unexpected(*args, **kw):
        calls.append(args)
        raise AssertionError("符合条件的缓存不应重新搜索")

    with (
        patch.object(main.state.engine, "engine", engine),
        patch.object(engine, "analyze", unexpected),
    ):
        ctx.request.get(url + "/api/records?meta=true&refresh=true")
        page = ctx.new_page()
        menu(page, url)
        page.click("#card-records")
        # 其他场景会安装可控时钟。直接观察初读和终态重读的实际 HTTP 响应。
        details = []

        def reloaded(response):
            if unquote(urlsplit(response.url).path) == "/api/records/imported/windows.sgf":
                details.append(response)
            return len(details) == 2

        with page.expect_response(reloaded):
            page.click('[data-f="imported/windows.sgf"]')
        for response in details:
            assert response.ok
            body = response.json()
            assert body["analysis"]["file"] == body["file"] == "imported/windows.sgf"
        page.evaluate("() => new Promise(ok => requestAnimationFrame(() => requestAnimationFrame(ok)))")
        page.click("#rv-home")
        expect(page.locator("#rv-analysis-status")).to_have_text("整盘分析完成")
        expect(page.locator("#rv-moveinfo")).to_contain_text("23.0%")
        expect(page.locator("#rv-moveinfo")).to_contain_text("E5")
        expect(page.locator('#rv-keys [data-n="1"]')).to_have_count(1)
        page.close()
    assert calls == []
    assert cache.read_bytes() == raw
    print("通过：Windows 子目录缓存终态重读保留估值、一选和关键手，零搜索")


def review_subscription(ctx, url, folder):
    """语言重建、原位导航和只看当前手都不能取消同位置的首报。"""
    record = folder / "subscription.sgf"
    record.write_bytes(b"(;SZ[9];B[aa];W[])")
    ctx.request.get(url + "/api/records?meta=true&refresh=true")
    page = ctx.new_page()
    page.add_init_script("""
      window.hintStarts = [];
      const originalFetch = window.fetch;
      window.fetch = (url, init) => {
        if (String(url).includes("/api/review/hint/stream?"))
          hintStarts.push({url:String(url),signal:init.signal});
        return originalFetch(url, init);
      };
    """)
    held = []
    page.route("**/api/review/hint/stream?*", lambda r: held.append(r))
    page.route(
        "**/api/review/analyze", lambda r: r.fulfill(json={"kind": "idle", "status": "paused"})
    )
    menu(page, url)
    page.click("#card-records")
    page.click('[data-f="subscription.sgf"]')
    page.click("#rv-home")
    with page.expect_request("**/api/review/hint/stream?*"):
        page.click("#rv-hint")
    for control in ["#nav-lang", "#rv-only", "#rv-home", "#nav-lang"]:
        page.click(control)
        page.evaluate("() => new Promise(requestAnimationFrame)")
        assert page.evaluate("hintStarts.map(x=>x.signal.aborted)") == [False], control
    assert len(held) == 1
    frame = {
        "to_play": 1,
        "move_count": 0,
        "winrate_black": 0.56,
        "score_lead_black": 1,
        "recommend_pass": False,
        "moves": [
            {"point": 0, "order": 0, "pv": [0], "winrate_black": 0.56, "score_lead_black": 1}
        ],
        "visits": 20,
        "budget_visits": 40,
        "ai_visits": 40,
        "ownership": [0.0] * 81,
        "engine_id":"test", "thinking": False,
        "stop_reason": "visits","pass_winrate_black":None,"pass_score_lead_black":None,
    }
    frame["record_version"] = hashlib.sha256(record.read_bytes()).hexdigest()
    held[0].fulfill(body=json.dumps(frame) + "\n", content_type="application/x-ndjson")
    expect(page.locator("#rv-hint-sec .hint-row:visible").first).to_be_visible()
    page.click("#nav-lang")
    assert page.evaluate("hintStarts.length") == 1
    with page.expect_request("**/api/review/hint/stream?*"):
        page.click("#rv-next")
    with page.expect_request("**/api/review/hint/stream?*"):
        page.click("#rv-next")
    assert page.evaluate("hintStarts[1].signal.aborted")
    other = folder / "subscription-new.sgf"
    other.write_bytes(b"(;SZ[9];B[bb];W[])")
    with page.expect_request("**/api/review/hint/stream?*"):
        page.evaluate("""() => window.dispatchEvent(new CustomEvent('open-review',
            {detail: {file:'subscription-new.sgf',moves:2}}))""")
    assert page.evaluate("hintStarts[2].signal.aborted && !hintStarts[3].signal.aborted")
    page.click("#rv-hint")
    assert page.evaluate(
        "hintStarts.map(x=>new URL(x.url,location.href).searchParams.get('moves'))"
    ) == ["0", "1", "2", "2"]
    assert page.evaluate("hintStarts[3].signal.aborted")
    # 同一浏览器上下文共享语言偏好，恢复进入本用例前的语言。
    page.click("#nav-lang")
    assert page.evaluate("hintStarts.length") == 4
    for route in held[1:]:
        route.abort("aborted")
    page.close()
    print("通过：首报前切语言、只看当前手与原位刷新复用订阅，导航换手和关闭有效")


def review_recompute(ctx, url, folder):
    """两个页面共享暂停前缀，重算首报之前即清掉旧局面和出题入口。"""
    record = folder / "reset.sgf"
    record.write_bytes(b"(;SZ[9];B[aa];W[cc];B[gg])")
    cache = practice_cache(
        record,
        3,
        {
            1: {"point": 40, "winrate_black": 0.91, "score_lead_black": 9},
        },
        rates={0: 0.23, 1: 0.23},
    )
    data = json.loads(cache.read_text("utf-8"))
    cache.unlink()
    ctx.request.get(url + "/api/records?meta=true&refresh=true")
    partial = {**data, "positions": data["positions"][:2]}
    a = {
        "job_id": "old",
        "seq": 4,
        "file": record.name,
        "record_version": data["record_version"],
        "status": "paused",
        "progress": 2,
        "total": 4,
        "analysis": partial,
    }
    b = {
        "job_id": "new",
        "seq": 0,
        "file": record.name,
        "record_version": data["record_version"],
        "status": "running",
        "progress": 0,
        "total": 4,
    }
    empty = {**b, "seq": 1, "analysis": {**data, "positions": []}}
    error = {"code": "engine.exited", "args": {}}
    sockets = []
    pages = [ctx.new_page(), ctx.new_page()]

    def control(route):
        job = b if route.request.post_data_json["force"] else a
        route.fulfill(json={"kind": "job", "job": job})

    for p in pages:
        p.route_web_socket("**/ws", lambda ws: sockets.append(ws))
        p.route("**/api/review/analyze", control)
        p.route("**/api/review/snapshot?*", lambda r: r.fulfill(json={"kind": "job", "job": empty}))
        menu(p, url)
        p.click("#card-records")
        p.click('[data-f="reset.sgf"]')
        p.click("#rv-home")
        expect(p.locator('#rv-keys [data-n="1"]')).to_have_count(1)
        expect(p.locator("#rv-moveinfo")).to_contain_text("23.0%")
    pages[0].click("#rv-analyze")
    sockets[1].send(json.dumps({"type": "review_status", "job": {**b, "seq": 1}}))
    for p in pages:
        expect(p.locator("#rv-analysis-status")).to_have_attribute("data-state", "running")
        expect(p.locator("#rv-keys [data-n]")).to_have_count(0)
        expect(p.locator("#rv-moveinfo")).not_to_contain_text("23.0%")
        expect(p.locator("#rv-quick")).to_be_hidden()
    for p, ws in zip(pages, sockets, strict=True):
        with p.expect_response("**/api/review/snapshot?*"):
            ws.send(json.dumps({"type": "review_status", "job": a}))
        ws.send(
            json.dumps(
                {
                    "type": "review_error",
                    "error": error,
                    "job": {**b, "status": "error", "error": error, "seq": 2},
                }
            )
        )
        expect(p.locator("#rv-analysis-status")).to_have_attribute("data-state", "error")
        expect(p.locator("#rv-keys [data-n]")).to_have_count(0)
        expect(p.locator("#rv-moveinfo")).not_to_contain_text("23.0%")
        p.close()
    print("通过：重算前缀隔离、其他页面同步、首报前失败和过期事件")


def review_snapshot_race(ctx, url, folder):
    """终态重载与陌生作业核对交叉，两个返回顺序均须保留最新作业。"""
    record = folder / "overlap.sgf"
    record.write_bytes(b"(;SZ[9];B[aa];W[])")
    practice_cache(record, 2, {})
    ctx.request.get(url + "/api/records?meta=true&refresh=true")
    detail = ctx.request.get(url + "/api/records/overlap.sgf").json()
    initial = {
        "file": record.name,
        "record_version": detail["record_version"],
        "job_id": "one",
        "seq": 0,
        "status": "paused",
        "progress": 0,
        "total": 3,
    }
    done = {**initial, "seq": 1, "status": "done", "progress": 3}
    error = {"code": "engine.exited", "args": {}}
    failed = {**initial, "job_id": "two", "seq": 1, "status": "error", "error": error}
    for old_first in (True, False):
        page = ctx.new_page()
        sockets, reloads, snapshots = [], [], []
        page.route_web_socket("**/ws", lambda ws: sockets.append(ws))
        page.route(
            "**/api/review/analyze", lambda r: r.fulfill(json={"kind": "job", "job": initial})
        )
        menu(page, url)
        page.click("#card-records")
        page.click('[data-f="overlap.sgf"]')
        status = page.locator("#rv-analysis-status")
        expect(status).to_have_attribute("data-state", "paused")
        page.route("**/api/records/overlap.sgf", lambda route: reloads.append(route))
        page.route("**/api/review/snapshot?*", lambda route: snapshots.append(route))
        with page.expect_request("**/api/records/overlap.sgf"):
            sockets[-1].send(json.dumps({"type": "review_done", "job": done}))
        with page.expect_request("**/api/review/snapshot?*"):
            sockets[-1].send(json.dumps({"type": "review_error", "job": failed, "error": error}))
        # 浏览器分发 route 事件后，按指定顺序放行响应。
        page.evaluate("() => new Promise(requestAnimationFrame)")
        assert len(reloads) == len(snapshots) == 1
        for old in (old_first, not old_first):
            pending = reloads[0] if old else snapshots[0]
            with page.expect_response(pending.request.url):
                pending.fulfill(json=detail if old else {"kind": "job", "job": failed})
            page.evaluate(
                "() => new Promise(ok => requestAnimationFrame(() => requestAnimationFrame(ok)))"
            )
            if old and old_first:
                expect(status).to_have_text("整盘分析完成")
            else:
                expect(status).to_have_text("整盘分析失败")
        expect(status).to_have_attribute("data-state", "error")
        assert len(reloads) == len(snapshots) == 1
        page.close()
    print("通过：旧作业详情和新作业快照两种到达顺序保持相同结果")


def quick_hint_priority(ctx, url, folder):
    """让整谱分别在推荐首报之前、补算等待中到达，核对两栏使用相同的一选。"""
    record = folder / "priority.sgf"
    record.write_bytes(b"(;SZ[9]KM[6.5];B[dd];W[ee])")
    version = hashlib.sha256(record.read_bytes()).hexdigest()
    ctx.request.get(url + "/api/records?meta=true&refresh=true")
    full = {
        "file": record.name,
        "record_version": version,
        "visits": 160,
        "model": "test",
        "backend": "eigen",
        "pick_version": 2,
        "perspective": "black",
        "positions": [
            {
                "n": n,
                "winrate_black": rate,
                "score_lead_black": 1,
                "ownership": [0] * 81,
                "best": {"point": 30, "winrate_black": 0.82, "score_lead_black": 6}
                if n == 0
                else None,
            }
            for n, rate in enumerate([0.81, 0.50, 0.46])
        ],
    }
    sockets = []

    def remember_socket(ws):
        sockets.append(ws)

    for before_first in (True, False):
        page = ctx.new_page()
        page.route_web_socket("**/ws", remember_socket)
        page.route("**/api/review/snapshot?*", lambda r: r.fulfill(json={"kind":"job","job":{
            "job_id":"fixture","seq":1,"file":record.name,"record_version":version,
            "status":"running","progress":3,"total":3,"analysis":full}}))
        page.route(
            "**/api/review/analyze", lambda r: r.fulfill(json={"kind": "idle", "status": "paused"})
        )
        menu(page, url)
        page.click("#card-records")
        page.click('[data-f="priority.sgf"]')
        page.click("#rv-home")
        page.click("#rv-next")
        expect(page.locator("#rv-label")).to_have_text("1 / 2")
        # 固定两道闸门。N+1 命中候选，只有 N−1 可能需要补算。
        page.evaluate(
            r"""version => {
          const original = window.fetch;
          window.queries = [];
          window.fetch = (path, init) => {
            const report = {record_version:version,move_count:1, to_play:2, winrate_black:.5, score_lead_black:0,
              visits:80, budget_visits:100000, ai_visits:160, engine_id:"test",thinking:false, stop_reason:"visits",pass_winrate_black:null,pass_score_lead_black:null,ownership:Array(81).fill(0),recommend_pass:false,
              moves:[{point:40, order:0, winrate_black:.46, score_lead_black:1}]};
            if (path.startsWith('/api/review/hint/stream?')) {
              return new Promise(ok => window.firstReport = () =>
                ok(new Response(JSON.stringify(report)+'\n')));
            }
            if (path.startsWith('/api/review/hint?')) {
              window.queries.push(new URL(path, location.href).searchParams.get('moves'));
              return new Promise(ok => window.finishQuick = () =>
                ok(Response.json({...report, record_version:version, move_count:0, to_play:1,
                  winrate_black:.17, moves:[{...report.moves[0],point:0}]})));
            }
            return original(path, init);
          };
        }""",
            version,
        )
        page.click("#rv-hint")
        page.wait_for_function("() => !!window.firstReport")
        if not before_first:
            page.evaluate("firstReport()")
            page.wait_for_function("() => !!window.finishQuick")
        sockets[-1].send(
            json.dumps(
                {
                    "type": "review_status",
                    "job": {"job_id":"fixture","seq":1,"file": record.name,
                    "record_version": version,
                    "status": "running",
                    "progress": 3,
                    "total": 3,
                    "analysis": full},
                }
            )
        )
        expect(page.locator("#rv-analysis-status")).to_contain_text("已分析 2/2 手")
        if before_first:
            page.evaluate("firstReport()")
        else:
            expect(page.locator(".review-live .previous-row .hint-grade")).to_have_text("一选")
            page.evaluate("finishQuick()")
        expect(page.locator(".review-live .hint-row:visible")).to_have_count(1)
        page.evaluate(
            "() => new Promise(ok => requestAnimationFrame(() => requestAnimationFrame(ok)))"
        )
        assert page.evaluate("window.queries") == ([] if before_first else ["0"])
        expect(page.locator(".review-live .previous-row .hint-delta")).to_have_text("−31.0")
        expect(page.locator(".review-live .previous-row .hint-grade")).to_have_text("一选")
        expect(page.locator("#rv-moveinfo .hint-grade")).to_have_text("一选")
        expect(page.locator("#rv-moveinfo .rv-change")).to_contain_text("−31.0")
        page.close()
    print("通过：订阅中整谱一选优先于尚未发起或迟到的上一手补算")


def review_curve_layout(ctx, url, folder):
    # 用固定六题覆盖长清单，避免依赖引擎得出某个精确胜率。
    record = folder / "curve.sgf"
    shutil.copyfile(FRONTEND / "tests/fixtures/sample.sgf", record)
    picks = {
        n: {"point": i, "winrate_black": 0.5, "score_lead_black": 7 if n % 2 else -7}
        for i, n in enumerate([9, 14, 22, 30, 44, 59])
    }
    practice_cache(record, 60, picks, size=19)
    page = ctx.new_page()
    menu(page, url)
    page.click("#card-records")
    page.click('[data-f="curve.sgf"]')
    curve = page.locator("#rv-curve")
    rows = page.locator("#rv-keys .key-list")
    side = page.locator(".review-side")
    expect(rows.locator("button")).to_have_count(3)

    def jump(fraction, move):
        box = curve.bounding_box()
        curve.click(position={"x": 1 + (box["width"] - 2) * fraction, "y": box["height"] / 2})
        expect(page.locator("#rv-label")).to_have_text(f"{move} / 60")
        expect(page.locator("#rv-curve-position")).to_have_text(f"{move} / 60")

    for _ in range(2):
        jump(0.5, 30)
        expect(page.locator("#rv-moveinfo .rv-loss")).to_be_visible()
        # 821px 高度下，三行精选合计为小数像素，向下取整不能吃掉第三行。
        for w, h, target in [
            (1366, 768, 120), (1280, 821, 125), (1440, 900, 135),
            (2560, 1440, 180), (1920, 1080, 160),
        ]:
            page.set_viewport_size({"width": w, "height": h})
            box = curve.bounding_box()
            assert 110 <= box["height"] <= 180 and abs(box["height"] - target) <= 3, (w, h, box)
            assert box["width"] > box["height"]
            assert side.evaluate("s => s.scrollHeight <= s.clientHeight + 1"), (w, h)
            assert rows.evaluate("s => s.scrollHeight <= s.clientHeight + 1")
        page.click("#key-all")
        expect(rows.locator("button")).to_have_count(6)
        assert rows.evaluate("s => s.scrollHeight <= s.clientHeight + 1")
        assert side.evaluate("s => s.scrollHeight <= s.clientHeight + 1")
        expect(page.locator("#rv-analyze")).to_be_in_viewport()
        page.locator("header .board-scale input").press("Home")
        assert curve.bounding_box()["height"] == box["height"]
        page.click("header [data-scale=reset]")
        page.set_viewport_size({"width": 1366, "height": 768})
        assert rows.evaluate("s => s.scrollHeight > s.clientHeight")
        assert rows.evaluate("""s => {
            const h = s.firstElementChild.getBoundingClientRect().height;
            return Math.abs(s.clientHeight - Math.round(s.clientHeight / h) * h) < 1;
        }""")
        rows.locator("button").last.focus()
        assert rows.evaluate("s => s.scrollTop > 0")
        assert side.evaluate("s => s.scrollTop === 0")
        page.click("#key-all")
        expect(rows.locator("button")).to_have_count(3)
        jump(0, 0)
        jump(1, 60)
        page.click("#nav-lang")

    page.set_viewport_size({"width": 390, "height": 844})
    page.click('.rv-tabs [data-tab="chart"]')
    assert curve.bounding_box()["height"] == 142
    for x, n in [(0, 0), (0.5, 30), (1, 60)]:
        jump(x, n)
    assert page.locator("#screen-review").evaluate("s => s.scrollWidth === s.clientWidth")
    page.close()
    print("通过：双语复盘曲线高度、六手清单、局部滚动和桌面及窄屏曲线跳转")


def assert_released(ctx, page, refs):
    # 原生 close、焦点转移和 ResizeObserver 可能仍在浏览器队列中。
    # 每轮先让页面有机会完成布局，再回收。持续持有节点仍会失败。
    session = ctx.new_cdp_session(page)
    try:
        for _ in range(5):
            page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
            session.send("HeapProfiler.collectGarbage")
            retained = page.evaluate(
                "key => window[key].map(x=>x.deref()?.id).filter(id=>id!==undefined)", refs
            )
            if not retained:
                return
        raise AssertionError(f"界面卸载后仍保留节点 {retained}")
    finally:
        session.detach()


def practice_order(ctx, url, folder):
    record = folder / "order.sgf"
    record.write_bytes(b"(;SZ[9];B[dd];W[ee];B[ff];W[cc];B[gg];W[gc];B[db];W[ed];B[bd];W[be])")
    # 损目排名为 9、2、10、1。精选仍取前三手，练习时按原谱顺序。
    picks = {
        n: {"point": i, "winrate_black": 0.5, "score_lead_black": lead}
        for i, (n, lead) in enumerate([(1, 3), (2, -7), (9, 9), (10, -5)])
    }
    practice_cache(
        record,
        10,
        picks,
        rates={1: 0.55, 2: 0.52, 8: 0.58},
        model="kata1-tf3-b11c768-s12802M-d6703M.bin.gz",
    )
    page = ctx.new_page()
    menu(page, url)
    page.click("#card-records")
    page.click('[data-f="order.sgf"]')
    rows = page.locator(".key-list [data-n]")
    expect(rows).to_have_count(3)
    assert rows.evaluate_all("rows => rows.map(row => +row.dataset.n)") == [2, 9, 10]
    expect(rows.nth(0).locator(".key-delta")).to_have_text("+3.0")
    expect(rows.nth(0).locator("b")).to_have_text("−7.0目")
    expect(rows.nth(1).locator(".key-delta")).to_have_text("−8.0")
    expect(page.locator("#rv-analysis-source")).to_contain_text("KataGo TF3")
    expect(page.locator("#screen-review")).not_to_contain_text(".bin.gz")
    page.click('.key-list [data-n="9"]')
    page.evaluate("window.oldReveal = document.querySelector('#practice-reveal')")
    page.click("#practice-reveal")
    page.evaluate("window.oldPair = document.querySelector('#practice-pair')")
    expect(page.locator(".compare-list .key-delta").first).to_contain_text("−8.0")
    expect(page.locator(".practice-content")).not_to_contain_text(".bin.gz")
    page.click("#practice-reset")
    expect(page.locator("#practice-title")).to_contain_text("第 9 手")
    page.click("#practice-reveal")
    page.click("#practice-next")
    expect(page.locator("#practice-title")).to_contain_text("第 10 手")
    page.click("#practice-reveal")
    expect(page.locator("#practice-next")).to_be_disabled()
    page.evaluate("""() => {
        window.oldPractice = Array.from(document.querySelectorAll(
            'dialog.practice-dialog, #practice-canvas, #practice-title, #practice-back'
        )).map(x => new WeakRef(x));
    }""")
    # 同一浏览器上下文中，模拟时钟会在定时器完成前保存调度时的调用栈。
    # 等待返回原谱的游标写入真实完成，再检查窗口是否仍被持有。
    with page.expect_response(
        lambda reply: reply.url.endswith("/api/records/cursor")
        and reply.request.post_data_json["file"] == "order.sgf"
        and reply.request.post_data_json["moves"] == 10
    ) as saved_cursor:
        page.click("#practice-back")
    assert saved_cursor.value.ok
    expect(page.locator("#rv-label")).to_have_text("10 / 10")
    page.evaluate("() => {oldReveal.click(); oldPair.click(); delete window.oldReveal; delete window.oldPair}")
    expect(page.locator("dialog[open]")).to_have_count(0)
    assert page.evaluate("oldPractice.length") == 4
    assert_released(ctx, page, "oldPractice")
    page.click("#key-all")
    assert rows.evaluate_all("rows => rows.map(row => +row.dataset.n)") == [1, 2, 9, 10]
    expect(rows.nth(1).locator(".key-delta")).to_have_text("+3.0")
    page.click("#key-all")
    review_panes(page)
    page.close()
    print("通过：精选和全部关键手按手数升序，下一题向后，重试及返回定位正确")


def review_panes(page):
    # 真实前后端，推荐流固定为五个候选，确保两栏在最长的常规状态下都能读全。
    hint = {
        "move_count": 9,
        "to_play": 2,
        "winrate_black": 0.5,
        "score_lead_black": 0,
        "visits": 800,
        "budget_visits": 100000,
        "ai_visits": 160,
        "engine_id":"test", "thinking": False,"pass_winrate_black":None,"pass_score_lead_black":None,"stop_reason":"visits",
        "recommend_pass": False,
        "ownership": [0] * 81,
        "moves": [
            {"point": i, "order": i, "winrate_black": 0.5 + i * 0.02, "score_lead_black": i}
            for i in range(5)
        ],
    }
    page.route(
        "**/api/review/hint/stream*",
        lambda r: r.fulfill(content_type="application/x-ndjson", body=json.dumps({**hint,"record_version":parse_qs(urlsplit(r.request.url).query)["record_version"][0]}) + "\n"),
    )
    page.click("#rv-prev")
    expect(page.locator("#rv-label")).to_have_text("9 / 10")
    board = page.locator("#rv-canvas")
    before = board.bounding_box()
    expect(page.locator('.navigation [aria-current="page"]')).to_have_id("nav-review")
    page.click("#rv-open")
    expect(page.locator("#rv-hint.on")).to_have_attribute("aria-pressed","true")
    expect(page.locator("#screen-review")).to_have_class(re.compile("with-hints"))
    expect(page.locator("#rv-hint-sec .hint-row:visible")).to_have_count(5)
    assert before == board.bounding_box()
    variation_size(page, before)
    for retry in ("重试整盘分析", "Retry full analysis"):
        expect(page.locator(".review-live .played-row")).to_be_visible()
        expect(page.locator(".review-side #rv-moveinfo")).to_be_visible()
        assert page.locator(".review-pane").evaluate_all(
            "panes => panes.length === 2 && panes.every(p => p.scrollHeight <= p.clientHeight + 1)"
        )
        expect(page.locator(".analysis-tools details")).to_have_count(0)
        # 隔离服务无引擎，直接检查失败状态和携带原谱版本的强制重算。
        redo = page.get_by_role("button", name=retry, exact=True)
        expect(redo).to_be_visible()
        with page.expect_request("**/api/review/analyze") as pending:
            redo.press("Enter")
        body = pending.value.post_data_json
        assert body["force"] is True
        assert body["file"] == "order.sgf"
        assert body["record_version"]
        expect(redo).to_be_visible()
        page.click("#nav-lang")
    print("通过：双栏、五个候选、落子方胜率变化、模型名称和双语重试")


def variation_size(page, before):
    # 原谱、变化图和大小滑杆都使用左右键。调整时只应改变焦点所在的控件。
    path = "**/api/hint/variation"
    line = [{"point": p, "color": 2 - i % 2, "captured": []} for i, p in enumerate([0, 1, 2])]
    page.route(path, lambda r: r.fulfill(
        content_type="application/x-ndjson", body=json.dumps({"moves": line, "done": True, "record_version":r.request.post_data_json["record_version"],"move_count":r.request.post_data_json["moves"]}) + "\n",
    ))
    slider = page.locator("header .board-scale input")
    slider.press("ArrowLeft")
    assert board_box(page, "#rv-canvas")["width"] < before["width"]
    expect(page.locator("#rv-label")).to_have_text("9 / 10")
    page.locator("#rv-hint-sec .hint-row").first.click()
    step = page.locator("#screen-review .variation-bar output")
    expect(step).to_contain_text("2 / 2")
    slider.press("ArrowLeft")
    expect(step).to_contain_text("2 / 2")
    page.set_viewport_size({"width": 390, "height": 844})
    page.click("header [data-scale=toggle]")
    slider.press("ArrowLeft")
    slider.press("Escape")
    expect(step).to_contain_text("2 / 2")
    page.keyboard.press("ArrowLeft")
    expect(step).to_contain_text("1 / 2")
    page.keyboard.press("Escape")
    expect(step).to_be_hidden()
    page.set_viewport_size({"width": 1366, "height": 768})
    page.click("header [data-scale=reset]")
    assert board_box(page, "#rv-canvas") == before
    expect(page.locator("#rv-label")).to_have_text("9 / 10")
    expect(page.locator("#rv-hint-sec .hint-row:visible")).to_have_count(5)
    page.unroute(path)
    print("通过：调节大小时原谱、推荐和变化图步数保持，收起后方向键和退出恢复")


def paired_review(page):
    # 一条线短一手，不能用另一条的长度推进。等价的棋局、预算和题目须随两条请求一起发送。
    seen = {}
    failed = False

    def reply(route):
        body = route.request.post_data_json
        line = body["line"]
        seen[line] = body
        if failed and line == "top":
            route.fulfill(status=409, json={"detail": {"code": "practice.unavailable", "args": {}}})
            return
        points = [40, 41, 43] if line == "played" else [0, 9]
        assert body["point"] == points[0]
        steps = [
            {"point": point, "color": 2 - i % 2, "captured": []}
            for i, point in enumerate(points)
        ]
        route.fulfill(
            content_type="application/x-ndjson",
            body=json.dumps({"moves":steps,"done":True,"record_version":body["record_version"],"move_count":body["n"]-1}) + "\n",
        )

    path = "**/api/review/practice"
    page.route(path, reply)
    try:
        page.click("#practice-pair")
        expect(page.locator('[data-jump="next"]')).to_be_enabled()
        assert seen["played"]["basis"] == seen["top"]["basis"]
        for field in ("model", "backend", "visits", "record_version", "n"):
            assert seen["played"][field] == seen["top"][field]
        page.keyboard.press("ArrowRight")
        expect(page.locator(".pair-controls output")).to_contain_text("1/1")
        expect(page.locator('[data-jump="next"]')).to_be_disabled()
        original = board_box(page, "#pair-played")
        page.locator(".pair-title input").press("ArrowLeft")
        left = board_box(page, "#pair-played")
        right = board_box(page, "#pair-top")
        assert left["width"] == right["width"] < original["width"]
        assert left["y"] == right["y"]
        expect(page.locator(".pair-controls output")).to_contain_text("1/1")
        page.set_viewport_size({"width": 390, "height": 844})
        page.click('[data-switch-line="top"]')
        expect(page.locator("#pair-top")).to_be_visible()
        expect(page.locator("#pair-played")).to_be_hidden()
        expect(page.locator("#practice-canvas")).to_be_hidden()
        expect(page.locator(".pair-controls output")).to_contain_text("1/1")
        page.keyboard.press("Escape")
        expect(page.locator("#practice-canvas")).to_be_visible()
        expect(page.locator("#practice-pair")).to_be_visible()
        assert board_box(page, "#practice-canvas") == board_box(page, "#rv-canvas")
        page.set_viewport_size({"width": 1366, "height": 768})
        failed = True
        page.click("#practice-pair")
        expect(page.locator("#pair-status")).to_contain_text("请返回原谱重新选题")
        expect(page.locator('[data-jump="next"]')).to_be_disabled()
        page.click("#pair-close")
    finally:
        page.unroute(path, reply)
    print("通过：双线基准、共同可用步数、窄屏同位切换、失败返回")


def practice_review(ctx, url, folder):
    record = folder / "exercise.sgf"
    record.write_bytes(b"(;SZ[9]KM[7.5]CP[IfGo]IGHC[W];B[dd];W[ee])")
    cache = practice_cache(
        record, 2, {2: {"point": 0, "winrate_black": 0.3, "score_lead_black": -8}}
    )
    game = protected_game(ctx, url, folder)
    files = (record, cache)
    before = [p.read_bytes() for p in files]
    page = ctx.new_page()
    menu(page, url)
    page.click("#card-records")
    page.click('[data-f="exercise.sgf"]')
    expect(page.locator('#rv-keys [data-side="2"]')).to_have_attribute("aria-pressed", "true")
    page.click("#rv-next")
    expect(page.locator("#rv-label")).to_have_text("1 / 2")
    page.set_viewport_size({"width": 390, "height": 844})
    expect(page.locator("#rv-quick")).to_be_in_viewport()
    page.click('[data-tab="keys"]')
    expect(page.locator(".key-list")).to_be_visible()
    expect(page.locator('.rv-tabs [aria-pressed="true"]')).to_have_attribute("data-tab","keys")
    expect(page.locator('#screen-review')).to_have_attribute("data-tab","keys")
    page.click("#rv-quick")
    expect(page.locator("#practice-title")).to_contain_text("第 2 手")
    page.keyboard.press("Escape")
    expect(page.locator("#rv-label")).to_have_text("2 / 2")
    page.click('[data-tab="live"]')
    page.set_viewport_size({"width": 1366, "height": 768})
    page.click("#rv-prev")
    expect(page.locator("#rv-label")).to_have_text("1 / 2")
    before_box = page.locator("#rv-canvas").bounding_box()
    page.click('.key-list [data-n="2"]')
    expect(page.locator(".compare-list")).to_have_count(0)
    board = page.locator("#practice-canvas")
    assert before_box == board.bounding_box()
    page.click(".practice-inner [data-scale=more]")
    enlarged = board_box(page, "#practice-canvas")
    assert enlarged == board_box(page, "#rv-canvas")
    assert enlarged["width"] > before_box["width"]
    page.click(".practice-inner [data-scale=reset]")
    assert board_box(page, "#practice-canvas") == before_box
    size = board.bounding_box()["width"]
    board.click(position={"x": size / 10, "y": size / 10})
    expect(page.locator(".compare-list")).to_contain_text("命中一选")
    expect(page.locator(".compare-list .key-delta")).to_have_count(3)
    assert before_box == board.bounding_box()
    paired_review(page)
    # 同参数重算后不能把新一选作为旧题的第一手。
    changed = json.loads(before[1])
    changed["positions"][1]["best"]["point"] = 2
    cache.write_text(json.dumps(changed), encoding="utf-8")
    try:
        page.click('[data-line="top"]')
        expect(page.locator("#practice-note")).to_contain_text("请返回原谱重新选题")
        expect(page.locator("#practice-steps")).to_be_hidden()
        expect(page.locator(".compare-list")).to_contain_text("A9")
    finally:
        cache.write_bytes(before[1])
    page.click("#practice-reset")
    page.click("#practice-pass")
    expect(page.locator("#practice-note")).to_contain_text("未评分")
    expect(page.locator(".compare-list .key-delta")).to_have_count(2)
    page.click("#practice-back")
    expect(page.locator("#rv-label")).to_have_text("2 / 2")
    assert board_box(page, "#rv-canvas")["width"] < before_box["width"]
    page.click("header [data-scale=reset]")
    assert board_box(page, "#rv-canvas") == before_box
    assert [p.read_bytes() for p in files] == before
    assert_game_preserved(game, protected_game(ctx, url, folder))
    with page.expect_response("**/api/records/cursor") as cursor:
        page.click("#rv-back")
    assert cursor.value.json()["ok"]
    page.click("#nav-home")
    expect(page.locator(".recent-game").first).to_contain_text("上次看到第 2 手")
    page.locator(".recent-game").first.click()
    expect(page.locator("#rv-label")).to_have_text("2 / 2")
    page.set_viewport_size({"width": 390, "height": 844})
    page.wait_for_function(
        """() => {
            const box = document.querySelector('#rv-canvas').getBoundingClientRect();
            const bar = document.querySelector('.review-bar').getBoundingClientRect();
            return box.width > 300 && box.right <= innerWidth && box.bottom <= bar.top + 1;
        }"""
    )
    resume_replaced_record(page, record)
    page.close()
    print("通过：按执色选题、重算、重试隔离、同名换谱、旧游标与删除源谱")


def resume_replaced_record(page, record):
    # 仅路径相同不能沿用旧位置，刷新标签页也要验证版本。
    page.click("#rv-back")
    record.write_bytes(b"(;SZ[9]PB[Changed];B[aa];W[cc])")
    page.click("#card-resume-review")
    expect(page.locator("#rv-black")).to_have_text("Changed")
    expect(page.locator("#rv-label")).to_have_text("0 / 2")
    page.click("#rv-next")
    page.click("#rv-back")
    record.write_bytes(b"(;SZ[9]PB[Updated];B[aa];W[cc])")
    page.reload(wait_until="networkidle")
    page.click("#card-resume-review")
    expect(page.locator("#rv-black")).to_have_text("Updated")
    expect(page.locator("#rv-label")).to_have_text("0 / 2")
    page.click("#rv-next")
    page.click("#rv-back")
    page.evaluate("""() => {
        const cursor = JSON.parse(sessionStorage.getItem('ifgo.review'));
        delete cursor.version;
        sessionStorage.setItem('ifgo.review', JSON.stringify(cursor));
    }""")
    page.reload(wait_until="networkidle")
    page.click("#card-resume-review")
    expect(page.locator("#rv-label")).to_have_text("0 / 2")
    page.click("#rv-back")
    delete_fixture(record)
    page.click("#card-resume-review")
    expect(page.locator("#screen-menu.active")).to_be_visible()
    expect(page.locator("#card-resume-review")).to_be_hidden()


def terminal_retry(page, folder):
    # 嵌套目录中可已有导入棋谱。重试只允许新增一份，原棋谱必须保持不变。
    existing = {path: path.read_bytes() for path in folder.glob("*/*.sgf")}
    obstacle = folder / datetime.now().strftime("%Y-%m-%d")
    obstacle.write_bytes(b"busy")
    try:
        page.click("#btn-resign")
        page.click("#dlg-yes")
        page.click("#dlg-menu2")
        expect(page.locator("#save-notice")).to_contain_text("终局存档")
        expect(page.locator("#dlg-review")).to_have_count(0)
        page.click("#card-pvp")
        page.click("#dlg-start")
        expect(page.locator("#toast")).to_contain_text("终局存档")
        page.click("#dlg-cancel")
        assert (folder / ".pending-result").exists()
        assert (folder / ".unfinished.json").exists()
    finally:
        obstacle.unlink()
    page.click("#retry-save")
    expect(page.locator("#save-notice")).to_be_hidden()
    assert not (folder / ".pending-result").exists()
    assert not (folder / ".unfinished.json").exists()
    created = set(folder.glob("*/*.sgf")) - existing.keys()
    assert len(created) == 1
    assert next(iter(created)).parent == obstacle
    assert all(path.read_bytes() == original for path, original in existing.items())
    page.click("#card-pvp")
    page.click("#dlg-start")
    move_count(page, 0)
    page.click("#btn-resign")
    page.click("#dlg-yes")
    page.click("#dlg-review")
    expect(page.locator("#screen-review.active")).to_be_visible()
    expect(page.locator("#rv-label")).to_have_text("0 / 0")
    print("通过：终局失败阻止开局，重试只生成一份棋谱")


def delete_fixture(path):
    # 仅在 Windows 扫描线程短暂持有共享读句柄时等待，不掩盖其他错误或持久占用。
    deadline = time.monotonic() + 2
    while True:
        try:
            path.unlink()
            return
        except PermissionError as exc:
            if getattr(exc, "winerror", None) != 32 or time.monotonic() >= deadline:
                raise
            time.sleep(.02)


def trial_source(ctx, url, folder):
    # 新标签没有原标签的 sessionStorage，只能依靠试下快照核对来源。
    record = folder / "trial.sgf"
    record.write_bytes(b"(;SZ[9]PB[Original];B[aa];W[dd];B[bb])")
    version = hashlib.sha256(record.read_bytes()).hexdigest()

    def state():
        return ctx.request.get(url + "/api/state").json()

    def resume():
        tab = ctx.new_page()
        menu(tab, url)
        assert tab.evaluate("sessionStorage.getItem('ifgo.review')") is None
        tab.click("#card-resume-review")
        return tab

    result = ctx.request.post(
        url + "/api/session/takeover",
        headers={"Origin":url},
        data={
            "revision": state()["session"]["revision"],
            "file": record.name,
            "record_version": version,
            "moves": 2,
        },
    )
    assert result.ok
    trial = state()["game"]
    assert trial["review_source"]["version"] == version
    tab = resume()
    expect(tab.locator("#rv-label")).to_have_text("2 / 3")
    tab.close()
    record.write_bytes(b"(;SZ[9]PB[Replacement];B[cc];W[ee];B[ff])")
    tab = resume()
    expect(tab.locator("#rv-black")).to_have_text("Replacement")
    expect(tab.locator("#rv-label")).to_have_text("0 / 3")
    tab.close()
    delete_fixture(record)
    tab = resume()
    expect(tab.locator("#toast")).to_contain_text("棋谱不存在")
    expect(tab.locator("#screen-menu.active")).to_be_visible()
    expect(tab.locator("#card-resume-review")).to_be_hidden()
    current = state()["game"]
    assert current["id"] == trial["id"]
    assert current["moves"] == trial["moves"]
    tab.close()
    print("通过：新标签页从试下返回原谱，换谱归零，删除不影响试下")


def trial_start(page, current, folder):
    # 上一组留下了一盘原谱已删除的试下。只有试下时开正式棋不再需要放弃确认。
    first = current()["game"]["id"]
    expect(page.locator("#card-previous-trial")).to_be_hidden()
    page.click("#card-pvp")
    page.click("#preset-small")
    page.click("#dlg-start")
    move_count(page, 0)
    page.click("#btn-pass")
    move_count(page, 1)
    formal = current()["game"]["id"]
    page.click("#btn-menu")
    page.set_input_files(
        "#home-file",
        {
            "name": "rotate.sgf",
            "mimeType": "application/x-go-sgf",
            "buffer": b"(;SZ[9]PB[Test]PW[Trial];B[ee];W[ff];B[dd])",
        },
    )
    expect(page.locator("#rv-label")).to_have_text("0 / 3")
    page.click("#rv-next")
    page.click("#rv-takeover")
    expect(page.locator("#guard-return")).to_be_focused()
    page.click("#guard-secondary")
    move_count(page, 1)
    paused = (folder / ".unfinished.json").read_bytes()
    second = current()["game"]["id"]
    page.click("header [data-scale=more]")
    assert current()["game"]["id"] == second
    assert (folder / ".unfinished.json").read_bytes() == paused
    page.click("header [data-scale=reset]")
    page.click("#btn-pass")
    move_count(page, 2)
    return first, formal, paused, second


def trial_rotation(ctx, url, folder):
    page = ctx.new_page()
    menu(page, url)

    def current():
        return ctx.request.get(url + "/api/state").json()

    first, formal, paused, second = trial_start(page, current, folder)
    page.click("#btn-review")
    expect(page.locator("#rv-label")).to_have_text("1 / 3")
    page.click("#nav-exit")
    page.click("#exit-cancel")
    expect(page.locator("#rv-label")).to_have_text("1 / 3")
    page.click("#rv-next")
    canvas = page.locator("#rv-canvas")
    edge = canvas.bounding_box()["width"] / 10
    canvas.click(position={"x": edge, "y": edge})
    move_count(page, 3)
    expect(page.locator("#session-guard")).to_have_count(0)
    latest = current()["game"]
    assert latest["moves"][-1]["point"] == 0
    expect(page.locator("#btn-previous-trial")).to_have_attribute(
        "title", re.compile("末手 停一手")
    )
    assert first not in (folder / ".trials.json").read_text(encoding="utf-8")
    page.click("#btn-previous-trial")
    move_count(page, 2)
    expect(page.locator("#btn-previous-trial")).to_have_attribute("title", re.compile("末手 A9"))
    assert current()["game"]["id"] == second
    page.click("#btn-review")
    expect(page.locator("#rv-label")).to_have_text("1 / 3")
    # 同一原谱上再次用按钮接管，旧的第三盘也应淘汰。
    page.click("#rv-takeover")
    move_count(page, 1)
    assert [t["id"] for t in current()["session"]["trials"]] == [current()["game"]["id"], second]
    assert (folder / ".unfinished.json").read_bytes() == paused
    trial_save_retry(page, folder)
    trial_menu(page, current, formal, second)
    trial_end_save_retry(page, folder)
    page.close()


def trial_menu(page, current, formal, second):
    page.set_viewport_size({"width": 390, "height": 844})
    page.click("#nav-lang")
    expect(page.locator("#btn-previous-trial")).to_have_text("Previous trial")
    page.click("#btn-menu")
    for entry in ["card-paused", "card-resume", "card-previous-trial", "card-resume-review"]:
        expect(page.locator("#" + entry)).to_be_visible()
    expect(page.locator("#card-previous-trial")).to_contain_text("Test vs Trial")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.click("#card-previous-trial")
    move_count(page, 2)
    assert current()["game"]["id"] == second
    page.click("#btn-menu")
    page.click("#card-paused")
    move_count(page, 1)
    assert current()["game"]["id"] == formal
    page.click("#btn-menu")
    page.reload(wait_until="networkidle")
    expect(page.locator("#card-current-trial")).to_be_visible()
    page.click("#card-previous-trial")
    expect(page.locator("#guard-return")).to_be_focused()
    page.keyboard.press("Escape")
    assert current()["game"]["id"] == formal
    print("通过：连续试下、按钮和落子接管、两盘轮换、窄窗双语入口、正式棋保护")


def trial_end_save_retry(page, folder):
    page.click("#nav-lang")
    page.click("#card-previous-trial")
    page.click("#guard-secondary")
    move_count(page, 2)
    barrier = folder / ".trials.json.tmp"
    barrier.mkdir()
    try:
        page.click("#btn-pass")
        move_count(page, 3)
        expect(page.locator("#save-notice")).to_contain_text("试下保存失败")
        page.click("#btn-resign")
        page.click("#dlg-yes")
        page.click("#dlg-close")
        page.click("#btn-menu")
        summary = page.locator("#card-current-trial")
        expect(summary).to_contain_text("已下 3 手")
        expect(summary).to_contain_text("末手 停一手")
        expect(summary).to_contain_text("已结束")
    finally:
        barrier.rmdir()
    page.click("#retry-save")
    expect(page.locator("#save-notice")).to_be_hidden()
    saved = json.loads((folder / ".trials.json").read_bytes())["games"][0]
    assert saved["status"] == "ended"
    assert len(saved["moves"]) == 3
    print("通过：试下终局保存受阻时显示实际手数和结果，重试后持久化")


def trial_save_retry(page, folder):
    barrier = folder / ".trials.json.tmp"
    saved = folder / ".trials.json"
    previous = saved.read_bytes()
    barrier.mkdir()
    try:
        page.click("#btn-pass")
        expect(page.locator("#save-notice")).to_contain_text("试下保存失败")
        page.click("#btn-previous-trial")
        expect(page.locator("#toast")).to_contain_text("试下保存失败")
        assert saved.read_bytes() == previous
    finally:
        barrier.rmdir()
    page.click("#retry-save")
    expect(page.locator("#save-notice")).to_be_hidden()
    assert len(json.loads(saved.read_bytes())["games"][0]["moves"]) == 2
    print("通过：试下写入失败保留两盘，允许原地重试")


def retired_actions(ctx,url):
    page=ctx.new_page()
    menu(page,url)
    page.click("#nav-play")
    page.click("#btn-score")
    expect(page.locator("#dlg-confirm")).to_be_visible()
    page.evaluate("""() => {
        window.firstScore = ['dlg-confirm','dlg-continue'].map(id=>document.getElementById(id));
        window.sent = [];
        const send=window.fetch;
        window.fetch=(path,init)=>{
            if(init?.method==='POST')window.sent.push(path);
            return send(path,init);
        };
    }""")
    page.click("#dlg-continue")
    expect(page.locator("#btn-score")).to_be_enabled()
    page.click("#btn-score")
    expect(page.locator("#dlg-confirm")).to_be_visible()
    page.evaluate("() => { sent=[]; firstScore.forEach(el=>el.click()) }")
    expect(page.locator("#dlg-confirm")).to_be_visible()
    assert page.evaluate("sent") == []
    page.click("#dlg-continue")
    expect(page.locator("#btn-score")).to_be_enabled()
    page.click("#btn-menu")
    page.click("#card-records")
    page.locator(".records button[data-f]").first.click()
    expect(page.locator("#rv-slider")).to_be_enabled()
    page.click("#rv-home")
    page.click("#rv-back")
    assert page.evaluate("""() => {
        sent=[];
        const cursor=sessionStorage.getItem("ifgo.review");
        for (const id of ["btn-pass","btn-undo","btn-score","btn-suspend","rv-next"])
            document.getElementById(id).click();
        return cursor===sessionStorage.getItem("ifgo.review");
    }""")
    expect(page.locator("#card-resume")).to_be_visible()
    assert page.evaluate("sent") == []
    page.close()
    print("通过：旧点目确认、恢复和离屏控件均不能提交动作")


def component_styles(ctx, url):
    page = ctx.new_page()
    posts = []
    page.on("request", lambda req: posts.append(req.url) if req.method == "POST" and "/api/game/" in req.url else None)
    menu(page, url)

    def focus_ring(selector):
        item = page.locator(selector)
        expect(item).to_be_focused()
        assert item.evaluate("""el => {
            const style=getComputedStyle(el);
            return el.matches(':focus-visible') && style.outlineStyle !== 'none' &&
              parseFloat(style.outlineWidth) >= 2 && style.outlineColor !== 'transparent';
        }"""), selector

    def fits(selector):
        assert page.locator(selector).evaluate("el=>el.scrollWidth<=el.clientWidth+1"), selector

    def board_visible(selector):
        board = board_box(page,selector)
        toolbar = page.locator(".screen.active footer:is(.controls,.review-bar)").bounding_box()
        assert board["x"]>=-1 and board["x"]+board["width"]<=page.viewport_size["width"]+1
        assert board["y"]+board["height"]<=toolbar["y"]+1
        fits("header")
        fits(".screen.active")

    for lang in ("zh","en"):
        for width,height in ((1366,768),(320,700)):
            page.set_viewport_size({"width":width,"height":height})
            page.emulate_media(forced_colors="active")
            assert page.evaluate("matchMedia('(forced-colors: active)').matches")
            page.locator("#card-pvp").press("Enter")
            expect(page.locator("#preset-small")).to_be_visible()
            focus_ring("#preset-small")
            for group,value in (("size","13"),("time","free"),("komi","0.5")):
                selector = f'#seg-{group} [data-v="{value}"]'
                page.locator(selector).press("Space")
                focus_ring(selector)
                selected = page.locator(f'#seg-{group} [aria-pressed=true]')
                expect(selected).to_have_count(1)
                expect(selected).to_have_attribute("data-v",value)
                assert selected.evaluate("el=>getComputedStyle(el).textDecorationLine.includes('underline')")
            fits("#dialog")
            header_end = page.locator("#nav-lang").bounding_box()
            assert page.locator("#dialog").bounding_box()["y"] >= header_end["y"] + header_end["height"]
            page.keyboard.press("Escape")
            expect(page.locator("#card-pvp")).to_be_focused()
            page.locator("#nav-kit").press("Enter")
            expect(page.locator("#kit-apply")).to_have_accessible_name(re.compile(".+"))
            fits(".kit-picker")
            page.keyboard.press("Escape")
            page.click("#nav-play")
            board_visible("#play-canvas")
            page.locator("#btn-resign").press("Enter")
            focus_ring("#dlg-cancel")
            assert page.locator("#dlg-yes").evaluate("el=>getComputedStyle(el).borderStyle==='dashed'")
            page.keyboard.press("Escape")
            expect(page.locator("#btn-resign")).to_be_focused()
            if width == 320:
                page.locator('header [data-scale=toggle]').press("Enter")
                fits("header")
            slider = page.locator("header .board-scale input")
            slider.focus()
            focus_ring("header .board-scale input")
            assert slider.evaluate("e=>getComputedStyle(e).appearance") == "auto"
            # 仅比较滑杆内部，焦点框或相邻按钮变化不能代替滑块真实移动。
            def track():
                box = slider.bounding_box()
                return page.screenshot(clip={
                    "x":box["x"]+5, "y":box["y"]+5,
                    "width":box["width"]-10,"height":box["height"]-10
                })
            slider.press("Home")
            expect(slider).to_have_value("-8")
            first = track()
            slider.press("End")
            expect(slider).to_have_value("2")
            assert track() != first
            page.click("header [data-scale=reset]")
            expect(slider).to_have_value("0")
            if width == 320:
                page.keyboard.press("Escape")
                expect(page.locator("header [data-scale=toggle]")).to_be_focused()
            page.click("#nav-records")
            page.locator(".records button[data-f]").first.click()
            expect(page.locator("#rv-slider")).to_be_enabled()
            board_visible("#rv-canvas")
            page.locator("#rv-terr").press("Space")
            focus_ring("#rv-terr")
            expect(page.locator("#rv-terr")).to_have_attribute("aria-pressed","true")
            page.locator("#rv-terr").press("Space")
            page.locator("#nav-review").focus()
            focus_ring("#nav-review")
            assert page.locator("#toast").evaluate("el => el.getBoundingClientRect().top >= document.querySelector('header').getBoundingClientRect().bottom")
            page.click("#nav-home")
            expect(page.locator("#card-pvp")).to_be_visible()
        page.click("#nav-lang")
    assert posts == [], posts
    page.close()
    print("通过：双语宽窄屏强制颜色、按钮焦点、选中与危险操作、缩放和棋盘避让")


def exit_during_protection(ctx, url):
    """本页模拟另一标签发出的退出通知，不影响后续测试所需的临时服务。"""
    page = ctx.new_page()
    sockets = []
    page.route_web_socket("**/ws", lambda ws: sockets.append(ws))
    menu(page, url)
    page.click("#card-pvp")
    expect(page.locator("#dlg-start")).to_be_visible()
    page.evaluate("""() => {
        window.oldStart = document.querySelector('#dlg-start');
        window.oldSetup = Array.from(document.querySelectorAll('#dialog button'));
    }""")
    page.keyboard.press("Escape")
    page.click("#card-pvp")
    expect(page.locator("#setup-board")).to_have_attribute("data-size","19")
    page.evaluate("oldSetup.find(b => b.dataset.v === '9').click()")
    expect(page.locator("#setup-board")).to_have_attribute("data-size","19")
    expect(page.locator("#seg-size .on")).to_have_attribute("data-v","19")
    page.keyboard.press("Escape")
    page.click("#nav-records")
    page.locator(".records button[data-f]").first.click()
    page.evaluate("""() => {
        window.oldTakeover = document.querySelector('#rv-takeover');
        window.oldNext = document.querySelector('#rv-next');
    }""")
    page.click("#rv-takeover")
    expect(page.locator("#session-guard")).to_be_visible()
    sockets[0].send(json.dumps({"type": "exiting"}))
    expect(page.locator("#exit-screen")).to_be_focused()
    page.evaluate("() => { oldSetup.forEach(x => x.click()); oldTakeover.click(); oldNext.click() }")
    expect(page.locator("dialog")).to_have_count(0)
    page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
    page.close()
    print("通过：试下保护窗遇到退出通知后安全收尾")


def exit_program(ctx, url, folder):
    # 最后运行，真实关闭绑定临时端口的服务。
    first, second = ctx.new_page(), ctx.new_page()
    sockets, requests = [], []
    for page in (first, second):
        page.clock.install()
        page.add_init_script("""{
            const live = window.liveObservers = new Set();
            window.ResizeObserver = class extends ResizeObserver {
                observe(...args) { live.add(this); super.observe(...args) }
                disconnect() { live.delete(this); super.disconnect() }
            };
        }""")
        page.on("websocket", lambda ws: sockets.append(ws))
        page.on("request", lambda req: requests.append(req.url))
        menu(page, url)
    for page in (first, second):
        page.evaluate("""() => {
            window.oldButtons = Array.from(document.querySelectorAll('header button'));
            window.oldNodes = Array.from(document.querySelectorAll('header, #nav-kit, #nav-exit, .screen, #play-canvas, #rv-canvas')).map(x=>new WeakRef(x));
        }""")
    baseline = first.evaluate("liveObservers.size")
    assert baseline >= 3
    for _ in range(4):
        first.click("#nav-lang")
        first.click("#nav-kit")
        expect(first.locator("dialog[open]")).to_have_count(1)
        first.keyboard.press("Escape")
        expect(first.locator("dialog")).to_have_count(0)
        expect(first.locator("#nav-kit")).to_be_focused()
        assert first.evaluate("liveObservers.size") == baseline
    first.click("#nav-records")
    expect(first.locator('.navigation [aria-current="page"]')).to_have_id("nav-records")
    expect(first.locator("#lib-home")).to_be_visible()
    button = first.get_by_role("button", name="退出程序", exact=True)
    button.press("Enter")
    expect(first.locator("#exit-cancel")).to_be_focused()
    first.keyboard.press("Escape")
    expect(button).to_be_focused()
    assert url + "/api/app/exit" not in requests
    second.click("#nav-lang")
    second.set_viewport_size({"width": 320, "height": 640})
    expect(second.locator("#nav-exit")).to_have_accessible_name("Exit IfGo")
    for language, name in (("en","Home"), ("zh","棋桌")):
        if language == "zh":
            second.click("#nav-lang")
        current = second.locator('.navigation [aria-current="page"]:visible')
        expect(current).to_have_count(1)
        expect(current).to_have_accessible_name(name)
        expect(second.locator("#nav-home .badge")).to_be_in_viewport(ratio=1)
        assert second.locator("header").evaluate("h => h.scrollWidth === h.clientWidth")
    second.click("#nav-lang")
    expect(second.locator("#nav-kit")).to_have_accessible_name(re.compile("[a-zA-Z]"))
    assert second.locator("header").evaluate("h => h.scrollWidth === h.clientWidth")
    second.route("**/api/app/exit", lambda route: route.fulfill(status=404), times=1)
    second.click("#nav-exit")
    second.click("#exit-confirm")
    expect(second.locator("#exit-dialog [role=alert]")).to_contain_text("Ctrl+C")
    second.click("#exit-cancel")
    second.route("**/api/app/exit", lambda route: route.abort(), times=1)
    second.click("#nav-exit")
    second.click("#exit-confirm")
    expect(second.locator("#exit-dialog [role=alert]")).to_contain_text("Could not confirm")
    second.click("#exit-cancel")
    # 此时为上一场景结束的试下，阻断实际写入，验证失败后可以重试。
    barrier = folder / ".trials.json.tmp"
    barrier.mkdir()
    try:
        button.click()
        first.click("#exit-confirm")
        expect(first.locator("#exit-dialog [role=alert]")).to_contain_text("试下保存失败")
        assert ctx.request.get(url + "/api/state").ok
    finally:
        barrier.rmdir()
    # 让接管在服务已退出、页面已移除后才收尾。任何对旧按钮的写入都会触发 pageerror。
    second.click("#nav-records")
    second.locator(".records button[data-f]").first.click()
    expect(second.locator("#rv-takeover")).to_be_enabled()
    second.evaluate("""() => {
        const send = window.fetch;
        window.fetch = (path, init) => {
            if (path.startsWith('/api/records/import?')) return new Promise((_, reject) => {
                window.importWaiting = true;
                init.signal.addEventListener('abort', () => {
                    window.importStopped = true;
                    reject(init.signal.reason);
                }, {once:true});
            });
            if (path !== '/api/session/takeover') return send(path, init);
            return new Promise((_, reject) => {
                window.takeoverWaiting = true;
                init.signal.addEventListener('abort', () => {
                    window.takeoverStopped = true;
                    reject(init.signal.reason);
                }, {once:true});
            });
        };
    }""")
    second.evaluate("""() => {
        const input = document.querySelector('#rv-import-file');
        const files = new DataTransfer();
        files.items.add(new File(['(;SZ[9];B[cc])'], 'old.sgf', {type:'application/x-go-sgf'}));
        input.files = files.files;
        input.dispatchEvent(new Event('change', {bubbles:true}));
    }""")
    second.wait_for_function("window.importWaiting")
    second.click("#rv-takeover")
    second.wait_for_function("window.takeoverWaiting")
    second.click("#nav-kit")
    expect(second.locator("dialog[open]")).to_have_count(1)
    for page in (first, second):
        page.evaluate("""() => {
            oldButtons.push(...document.querySelectorAll(
                '.screen button, #kit-apply, #exit-confirm, header button'
            ));
            window.oldScale = document.querySelector('header .board-scale input');
        }""")
    requests.clear()
    first.locator("#exit-confirm").evaluate("b => { b.click(); b.click(); }")
    expect(first.locator("#exit-screen")).to_contain_text("IfGo 已退出")
    expect(second.locator("#exit-screen")).to_contain_text("KataGo has stopped")
    assert second.evaluate("window.takeoverStopped && window.importStopped")
    assert requests.count(url + "/api/app/exit") == 1
    assert len(sockets) == 2
    requests.clear()
    for page in (first, second):
        expect(page.locator("#exit-screen")).to_have_count(1)
        expect(page.locator("#exit-screen")).to_be_focused()
        expect(page.locator("dialog, .screen, canvas, #nav-exit")).to_have_count(0)
        assert page.evaluate("liveObservers.size") == 0
        assert page.evaluate("""() => {
            const before = JSON.stringify(localStorage);
            for (const button of oldButtons) button.click();
            oldScale.value = -4;
            oldScale.dispatchEvent(new Event('input', {bubbles:true}));
            delete window.oldButtons;
            delete window.oldScale;
            return before === JSON.stringify(localStorage);
        }""")
        expect(page.locator("dialog")).to_have_count(0)
        page.keyboard.press("ArrowRight")
        page.evaluate("""() => {
            for (const name of ['ifgo-kit', 'review-loaded', 'ifgo-reconnected', 'ifgo-instance'])
                window.dispatchEvent(new Event(name));
            window.dispatchEvent(new CustomEvent('open-review', {detail: 'old.sgf'}));
        }""")
        page.clock.fast_forward(6000)
        expect(page.locator("#exit-screen")).to_be_focused()
        assert_released(ctx, page, "oldNodes")
    assert len(sockets) == 2
    assert not requests, requests
    print("通过：退出确认、旧服务、断线、保存失败、重复点击、双语双页停止轮询与重连")


def library_focus_and_safe_text(ctx, url):
    page = ctx.new_page()
    page.clock.install()
    name = '<img src=x onerror="window.name=1">'
    row = {
        "file": 'a & "1".sgf',
        "date": "2026-12-25",
        "size": 9,
        "black": name,
        "white": "W",
        "moves": 1,
        "cursor": 0,
        "result": "?",
        "analysis_status": "none",
    }
    catalog = {
        "total": 2,
        "items": [{**row, "file": "old.sgf", "black": "B"}, row],
        "revision": 1,
        "invalid": 0,
        "error": False,
        "scanned": 2,
        "found": 2,
        "scanning": False,
    }
    page.route("**/api/records?*", lambda route: route.fulfill(json=catalog))
    menu(page, url)
    page.click("#nav-records")
    button = page.locator(".records button[data-f]").last
    button.focus()
    handle = button.element_handle()
    expect(page.locator(".records")).to_contain_text(name)
    expect(page.locator(".records img")).to_have_count(0)
    row["moves"] = 8
    catalog["items"].reverse()
    with page.expect_response("**/api/records?*"):
        page.clock.fast_forward(4500)
    expect(page.locator(".records tbody td").nth(5)).to_contain_text("8")
    assert handle.evaluate("el=>el===document.activeElement && el.dataset.row==='0'")
    # 同页重复导航保持导入锁。切屏和翻页解除原入口的锁，旧请求不能中断新请求。
    catalog["total"] = 31
    page.click("#nav-desk")
    page.evaluate("""() => {
        window.oldHome = document.querySelector('#home-file');
        const send = window.fetch;
        window.pendingUploads = [];
        window.fetch = (path,init) => {
            if (!String(path).startsWith('/api/records/import?')) return send(path,init);
            return new Promise(done=>pendingUploads.push(()=>done(Response.json({file:'late.sgf'}))));
        };
        window.upload = input => {
            const transfer = new DataTransfer();
            transfer.items.add(new File(['(;SZ[9];B[cc])'], 'part.sgf'));
            input.files = transfer.files;
            input.dispatchEvent(new Event('change',{bubbles:true}));
        };
        upload(oldHome);
    }""")
    page.click("#nav-desk")
    expect(page.locator("#home-import")).to_be_disabled()
    page.evaluate("upload(oldHome)")
    assert page.evaluate("pendingUploads.length") == 1
    page.click("#nav-records")
    expect(page.locator("#rec-import")).to_be_enabled()
    page.evaluate("upload(oldHome)")
    assert page.evaluate("pendingUploads.length") == 1
    page.evaluate("upload(document.querySelector('#rec-import-file'))")
    page.click("#nav-records")
    expect(page.locator("#rec-import")).to_be_disabled()
    page.click("#lib-next")
    expect(page.locator(".lib-pages")).to_contain_text("2 / 2")
    expect(page.locator("#rec-import")).to_be_enabled()
    page.evaluate("upload(document.querySelector('#rec-import-file'))")
    assert page.evaluate("pendingUploads.length") == 3
    page.evaluate("() => {pendingUploads[0]();pendingUploads[1]();}")
    expect(page.locator("#rec-import")).to_be_disabled()
    expect(page.locator(".lib-pages")).to_contain_text("2 / 2")
    page.click("#nav-desk")
    page.evaluate("pendingUploads[2]()")
    expect(page.locator("#home-import")).to_be_enabled()
    page.close()
    print("通过：列表保留焦点、外部文本安全、同页导入锁与跨页释放")


def delayed_detail(ctx, url, folder):
    """即使底层读取没有及时响应 abort 也不能在离屏后打开旧请求的棋谱。"""
    for name in ("Alpha", "Beta"):
        (folder / (name + ".sgf")).write_text(
            f"(;SZ[9]PB[{name}];B[cc];W[];B[gg])", encoding="ascii"
        )
    ctx.request.get(url + "/api/records?meta=true&refresh=true")
    page = ctx.new_page()
    menu(page, url)
    page.evaluate("""()=>{
      const send=window.fetch;
      window.errors=0;window.writes=[];
      window.fetch=async (path,init)=>{
        if(path==='/api/review/analyze'){
          const {file,record_version}=JSON.parse(init.body);
          window.writes.push([path,file]);
          return Response.json({kind:'job',job:{file,record_version,status:'running',seq:1,
            job_id:'review-'+file,progress:0,total:4}});
        }
        if(path==='/api/records/cursor')window.writes.push([path,JSON.parse(init.body).file]);
        if(path!=='/api/records/Beta.sgf' || !window.delayDetail)return send(path,init);
        window.delayDetail=false;
        init.signal.addEventListener('abort',()=>window.aborted=true,{once:true});
        const response=await send(path,{...init,signal:undefined});
        await new Promise(done=>window.releaseDetail=done);
        return window.corrupt?Response.json({detail:{code:'record.invalid_sgf',args:{}}},{status:400}):response;
      };
      new MutationObserver(()=>window.errors++).observe(document.getElementById('toast'),{childList:true,subtree:true});
    }""")
    page.click("#nav-records")
    page.click('[data-f="Alpha.sgf"]')
    expect(page.locator("#rv-black")).to_have_text("Alpha")
    expect(page.locator("#rv-slider")).to_be_enabled()
    page.click("#rv-next")
    page.click("#rv-next")
    expect(page.locator("#rv-label")).to_have_text("2 / 3")
    saved = page.evaluate("sessionStorage.getItem('ifgo.review')")
    for attempt in ("late", "error", "return"):
        page.click("#nav-records")
        page.evaluate(
            """bad=>{
          window.delayDetail=true;window.corrupt=bad;window.aborted=false;window.releaseDetail=null;
        }""",
            attempt == "error",
        )
        page.click('[data-f="Beta.sgf"]')
        page.wait_for_function("()=>!!window.releaseDetail")
        for selector in ("#rv-slider", "#rv-home", "#rv-prev", "#rv-next", "#rv-end"):
            expect(page.locator(selector)).to_be_disabled()
        page.keyboard.press("ArrowRight")
        page.locator("#rv-curve").click(position={"x": 10,"y":10})
        expect(page.locator("#rv-label")).to_have_text("2 / 3")
        expect(page.locator("#rv-slider")).to_have_value("2")
        expect(page.locator("#rv-curve-position")).to_have_text("2 / 3")
        assert page.evaluate("sessionStorage.getItem('ifgo.review')") == saved
        page.click("#nav-desk")
        expect(page.locator("#card-resume-review")).to_contain_text("Alpha")
        assert page.evaluate("aborted")
        if attempt == "return":
            page.click("#card-resume-review")
            expect(page.locator("#rv-black")).to_have_text("Alpha")
            expect(page.locator("#rv-label")).to_have_text("2 / 3")
        page.evaluate("""()=>{window.errors=0;window.releaseDetail();
          return new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)))}""")
        assert page.evaluate("errors") == 0
        assert page.evaluate("sessionStorage.getItem('ifgo.review')") == saved
        assert not page.evaluate("writes.filter(([_,file])=>file==='Beta.sgf')")
    page.click("#nav-records")
    page.click('[data-f="Beta.sgf"]')
    expect(page.locator("#rv-black")).to_have_text("Beta")
    expect(page.locator("#rv-label")).to_have_text("0 / 3")
    assert (
        page.evaluate(
            "writes.filter(([path,file])=>file==='Beta.sgf' && path.endsWith('/analyze')).length"
        )
        == 1
    )
    page.close()
    print("通过：离屏放弃详情，迟到成功、错误与重返均保留已接纳游标，主动重开只启动一次")


def delayed_menu(ctx, url):
    """离屏后开局读取、设置和下载都不能接管新页面或关掉后开的窗口。"""
    page = ctx.new_page()
    menu(page, url)
    if not page.locator("#btn-human-download").is_visible():
        page.click("#engine-toggle")
    page.evaluate("""()=>{
      const previous=window.fetch;
      window.fetch=async (path,init)=>{
        if(path==='/api/engines/download'){
          return await new Promise(ok=>window.finishDownload=()=>ok(Response.json({ok:true})));
        }
        if(path==='/api/state' && window.deferOpen){
          window.deferOpen=false;
          const result=await previous(path,{...init,signal:undefined});
          await new Promise(done=>window.finishSetup=done);
          return result;
        }
        if(path==='/api/diagnostics'){
          window.observing=true;
          return new Promise((_,reject)=>{
            init.signal.addEventListener("abort",()=>{
              window.stopped=true;reject(new DOMException('Closed','AbortError'))
            },{once:true});
          });
        }
        return previous(path,init);
      };
    }""")

    def settle(function):
        page.evaluate(
            "()=>{window."
            + function
            + "();return new Promise(ok=>requestAnimationFrame(()=>requestAnimationFrame(ok)))}"
        )

    page.evaluate("window.deferOpen=true")
    page.click("#card-pvp")
    page.wait_for_function("()=>!!window.finishSetup")
    page.click("#card-records")
    page.click("#lib-home")
    settle("finishSetup")
    expect(page.locator("#dlg-start")).to_have_count(0)
    for go_to_library in (True, False):
        page.evaluate("window.finishDownload=null")
        page.click("#btn-human-download")
        page.wait_for_function("()=>!!window.finishDownload")
        if go_to_library:
            page.click("#nav-records")
            expect(page.locator("#lib-home")).to_be_visible()
            settle("finishDownload")
            expect(page.locator("#lib-home")).to_be_visible()
            page.click("#lib-home")
        else:
            page.click("#card-pvp")
            page.fill("#in-black", "Keep my draft")
            settle("finishDownload")
            expect(page.locator("#in-black")).to_have_value("Keep my draft")
            expect(page.locator("#in-black")).to_be_focused()
            page.click("#dlg-cancel")
    page.click("#btn-diagnostics")
    page.wait_for_function("()=>window.observing")
    page.keyboard.press("Escape")
    page.wait_for_function("()=>window.stopped")
    expect(page.locator("#diagnostics")).to_have_count(0)
    page.close()
    print("通过：迟到下载和开局读取不覆盖当前页，诊断关闭取消读取")


def delayed_import_and_keys(ctx, url, folder):
    """发起页失去导航权后，已保存的文件留在库里，旧操作不能抢走新选择。"""

    def sgf(name):
        return f"(;SZ[9]PB[{name}];B[cc];W[];B[gg];W[gc])".encode()

    for name in ("First", "Chosen"):
        (folder / (name + ".sgf")).write_bytes(sgf(name))
    ctx.request.get(url + "/api/records?meta=true&refresh=true")
    page = ctx.new_page()
    menu(page, url)

    def choose(name):
        page.click("#nav-records")
        page.click(f'[data-f="{name}.sgf"]')
        expect(page.locator("#rv-black")).to_have_text(name)

    choose("First")
    slider = page.locator("#rv-slider")
    for _ in range(2):
        page.click("#rv-home")
        for direction, move in [("Right", 1), ("Right", 2), ("Left", 1)]:
            slider.press("Arrow" + direction)
            expect(page.locator("#rv-label")).to_have_text(f"{move} / 4")
            expect(slider).to_be_focused()
        page.click("#nav-lang")
    # 保留真实请求和响应，在浏览器消费响应之前插入导航。
    page.evaluate("""()=>{
      const send=window.fetch;
      window.fetch=async (path,init)=>{
        const result=await send(path,init);
        if (!String(path).startsWith('/api/records/import?'))return result;
        window.saved=await result.clone().json();
        await new Promise(done=>window.releaseImport=done);
        return result;
      };
    }""")
    files = []
    for i in range(3):
        page.evaluate("()=>{window.releaseImport=null;window.saved=null}")
        page.locator("#rv-import-file").set_input_files(
            {
                "name": "game.sgf",
                "mimeType": "application/x-go-sgf",
                "buffer": sgf("Late") if i != 1 else b"bad",
            }
        )
        page.wait_for_function("()=>!!window.releaseImport")
        expect(page.locator("#rv-import")).to_have_attribute("aria-busy", "true")
        expect(page.locator("#rv-import")).to_be_disabled()
        result = page.evaluate("saved")
        if i == 1:
            assert "detail" in result
        else:
            item = (folder / result["file"]).resolve()
            assert item.parent == (folder / "imported").resolve()
            assert item.exists()
            files.append(item)
        page.click("#nav-desk")
        expect(page.locator("#home-import")).to_have_attribute("aria-busy", "false")
        expect(page.locator("#home-import")).to_be_enabled()
        if i == 1:
            page.click("#nav-lang")
        choose("Chosen" if i != 1 else "First")
        page.click("#rv-home")
        page.click("#rv-next")
        expect(page.locator("#rv-label")).to_have_text("1 / 4")
        page.evaluate(
            "()=>{window.arrivals=0;window.addEventListener('open-review',()=>window.arrivals++,{once:true})}"
        )
        page.evaluate(
            "()=>{window.releaseImport();return new Promise(ok=>requestAnimationFrame(()=>requestAnimationFrame(ok)))}"
        )
        assert page.evaluate("arrivals") == 0
        expect(page.locator("#rv-label")).to_have_text("1 / 4")
        expect(page.locator("#rv-black")).to_have_text("Chosen" if i != 1 else "First")
        if i == 1:
            page.click("#nav-lang")
    assert all(item.is_file() for item in files)
    # 未改导航时仍应打开本次导入的棋谱。
    page.evaluate("()=>{window.releaseImport=null}")
    page.locator("#rv-import-file").set_input_files(
        {"name": "final.sgf", "mimeType": "application/x-go-sgf", "buffer": sgf("Opened")}
    )
    page.wait_for_function("()=>!!window.releaseImport")
    page.evaluate("()=>window.releaseImport()")
    expect(page.locator("#rv-black")).to_have_text("Opened")
    page.close()
    print("通过：聚焦滑杆一次步进一手，迟到的成功和错误不打断重新选择，当前导入自动打开")


def local_diagnostics(ctx, url):
    menu(ctx.new_page(), url)
    p = ctx.pages[-1]
    if not p.locator("#btn-diagnostics").is_visible():
        p.click("#engine-toggle")
    p.click("#btn-diagnostics")
    p.click("#diag-switch")
    expect(p.locator("#diagnostics [role=status]")).to_contain_text("记录中")
    with p.expect_download() as d:
        p.click("#diag-export")
    assert d.value.suggested_filename == "ifgo-diagnostics.jsonl"
    assert d.value.path().read_text("utf-8") == p.locator("#diagnostics pre").text_content()
    late = []
    p.on("download", lambda d: late.append(d.suggested_filename))
    p.evaluate("window.oldExport = document.querySelector('#diag-export')")
    p.click("#diag-switch")
    expect(p.locator("#diagnostics [role=status]")).to_contain_text("已关闭")
    p.keyboard.press("Escape")
    expect(p.locator("#diagnostics")).to_have_count(0)
    p.evaluate("oldExport.click()")
    p.click("#nav-lang")
    p.click("#btn-diagnostics")
    expect(p.locator("#diag-title")).to_have_text("Local diagnostics")
    p.click("#diag-close")
    p.click("#nav-lang")
    assert not late, late
    p.close()
    print("通过：本机诊断双语、计时、关闭与 JSONL 内容一致")


def main():
    with (
        TemporaryDirectory(prefix="ifgo-ui-") as tmp,
        isolated_server(Path(tmp).resolve()) as server,
    ):
        url, folder = server
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            errors = []
            try:
                ctx = browser.new_context(locale="zh-CN", viewport={"width": 1366, "height": 768})
                ctx.on(
                    "page", lambda page: page.on("pageerror", lambda err: errors.append(str(err)))
                )
                brand_and_upgrade(browser, url)
                library_focus_and_safe_text(ctx, url)
                local_diagnostics(ctx, url)
                kit_and_library(ctx, url)
                recent_polling(ctx, url)
                delayed_detail(ctx,url,folder)
                delayed_menu(ctx, url)
                delayed_import_and_keys(ctx, url, folder)
                setup_choices(ctx, url)
                page = two_tabs(ctx, url)
                component_styles(ctx, url)
                exit_during_protection(ctx, url)
                retired_actions(ctx,url)
                board_size(ctx, url)
                save_retry(page, folder)
                analysis_accuracy(ctx, url)
                quick_hint_versions(ctx, url, folder)
                quick_hint_priority(ctx, url, folder)
                review_snapshot_race(ctx, url, folder)
                review_recompute(ctx, url, folder)
                review_subscription(ctx, url, folder)
                review_reject_bad_cache(ctx, url, folder)
                review_windows_cache(ctx, url, folder)
                review_late_control(ctx, url, folder)
                stale_reports(ctx,url,folder)
                practice_review(ctx, url, folder)
                practice_order(ctx, url, folder)
                review_curve_layout(ctx, url, folder)
                recover_missing_state(ctx,url)
                ordered_update(ctx, url, legacy=False)
                ordered_update(ctx, url, legacy=True)
                terminal_retry(page, folder)
                trial_source(ctx, url, folder)
                trial_rotation(ctx, url, folder)
                exit_program(ctx, url, folder)
                ctx.close()
                assert not errors, errors
            finally:
                browser.close()


if __name__ == "__main__":
    main()
