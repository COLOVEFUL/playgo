"""外部对局格式转为 SGF。只从各格式的着手区取主线，统一走 SGF 的合法性检查。"""

from __future__ import annotations

import re

from playgo.errors import RecordError
from playgo.rules import BLACK, WHITE
from playgo.sgf import SgfGame, validate_import


def _point(x: int, y: int, size: int) -> int:
    if not (0 <= x < size and 0 <= y < size):
        raise RecordError
    return y * size + x


def _fixed_handicap(game: SgfGame) -> None:
    """GIB 和 NGF 只记录让子数，第三颗固定在左上。SGF 不套用这种布局。"""
    n, size = game.handicap, game.size
    if not 0 <= n <= 9:
        raise RecordError
    if n < 2:
        return
    if size not in {9, 13, 19}:
        raise RecordError(code="record.unsupported_sgf")
    low = 2 if size == 9 else 3
    high, mid = size - 1 - low, size // 2
    points = [(low, high), (high, low), (low, low), (high, high)][:n]
    if n >= 6:
        points.extend(((low, mid), (high, mid)))
    if n >= 8:
        points.extend(((mid, low), (mid, high)))
    if n in {5, 7, 9}:
        points.append((mid, mid))
    game.initial_stones = tuple((BLACK, _point(x, y, size)) for x, y in points)


def _gib(lines: list[str]) -> SgfGame:
    game = SgfGame(rule="")
    header = {}
    for line in lines:
        if line.startswith(r"\[") and line.endswith(r"\]"):
            key, _, value = line[2:-2].partition("=")
            header[key] = value
        elif line.startswith("INI "):
            if game.moves:
                raise RecordError
            game.handicap = int(line.split()[3])
        elif line.startswith(("STO ", "SKI ")):
            fields = line.split()
            color = {"1": BLACK, "2": WHITE}[fields[3]]
            point = None
            if fields[0] == "STO":
                point = _point(int(fields[4]), int(fields[5]), game.size)
            game.moves.append((color, point))

    game.black_name = header.get("GAMEBLACKNAME", "Black").partition("(")[0].strip()
    game.white_name = header.get("GAMEWHITENAME", "White").partition("(")[0].strip()
    info = dict(re.findall(r"(?:^|,)(\w+):(-?\d+)", header.get("GAMEINFOMAIN", "")))
    tag = header.get("GAMETAG", "")
    short = dict(re.findall(r"(?:^|,)([GWZ])(-?\d+)", tag))
    if date := re.search(r"C(\d{4}):(\d\d):(\d\d)", tag):
        game.date = "-".join(date.groups())
    # 贴目和胜差以 0.1 目为单位，新旧版分别写在 GAMEINFOMAIN 与 GAMETAG。
    komi = info.get("GONGJE", short.get("G", header.get("GAMEGONGJE")))
    game.komi = int(komi) / 10 if komi else (0.5 if game.handicap else 6.5)
    result = info.get("GRLT", short.get("W", ""))
    score = info.get("ZIPSU", short.get("Z"))
    if result in {"0", "1"} and score:
        game.result = f"{'B' if result == '0' else 'W'}+{int(score) / 10:g}"
    else:
        game.result = {"3": "B+R", "4": "W+R", "7": "B+T", "8": "W+T"}.get(result, "")
    _fixed_handicap(game)
    return game


def _ngf_result(text: str) -> str:
    if won := re.search(r"([黑白])中盘胜", text):
        return "B+R" if won[1] == "黑" else "W+R"
    if not (winner := re.search(r"(black|white)\s+(win|lose)", text)):
        return ""
    black = (winner[1] == "black") == (winner[2] == "win")
    score = re.search(r"\d+(?:\.\d+)?", text)
    margin = "R" if "resign" in text else "T" if "time" in text else ""
    return ("B+" if black else "W+") + (margin or (score[0] if score else ""))


def _ngf(lines: list[str]) -> SgfGame:
    # 保留可能为空的标题行。带 GI 前缀的旧版先黑后白，常规版先白后黑。
    if lines[0].startswith("GI") and lines[1].startswith("GI"):
        fields = [line[2:] for line in lines[:11]]
        black, white, date = fields[1], fields[2], fields[5]
        size, handicap, komi = fields[6], fields[7], fields[9]
        result = next((line for line in lines if line.startswith("IDB[")), "")
    else:
        size, white, black = lines[1:4]
        handicap, komi, date = lines[5], lines[7], lines[8]
        result = lines[10] if len(lines) > 10 else ""
    game = SgfGame(
        rule="",
        size=int(size),
        white_name=white.partition(" ")[0],
        black_name=black.partition(" ")[0],
        handicap=int(handicap),
        komi=float(komi),
        result=_ngf_result(result.lower()),
    )
    if not game.handicap and game.komi % 1 == 0:
        game.komi += 0.5
    if parts := re.match(r"(\d{4})-?(\d\d?)-?(\d\d?)", date):
        game.date = f"{parts[1]}-{parts[2]:0>2}-{parts[3]:0>2}"
    _fixed_handicap(game)
    for line in lines[9:]:
        if line.startswith("PM"):
            color = {"B": BLACK, "W": WHITE}[line[4]]
            x, y = ord(line[5]) - ord("B"), ord(line[6]) - ord("B")
            point = None if (x, y) == (-1, -1) else _point(x, y, game.size)
            game.moves.append((color, point))
    return game


def _ugf_sections(lines: list[str]) -> tuple[dict[str, str], list[str]]:
    # UGF/UGI 的 [ReviewNode] 等附加段不属于实战主线。
    section = ""
    header = {}
    data = []
    for line in lines:
        if line.startswith("[") and line.endswith("]"):
            section = line.lower()
        elif section == "[header]":
            key, _, value = line.partition("=")
            header[key.lower()] = value
        elif section == "[data]" and line:
            data.append(line)
    return header, data


def _ugf(lines: list[str]) -> SgfGame:
    header, data = _ugf_sections(lines)
    handicap, _, komi = header.get("hdcp", "0,").partition(",")
    game = SgfGame(
        rule=header.get("rules", ""),
        size=int(header["size"]),
        black_name=header.get("playerb", "Black").partition(",")[0],
        white_name=header.get("playerw", "White").partition(",")[0],
        date=header.get("date", "").partition(",")[0].replace("/", "-"),
        handicap=int(handicap),
        komi=float(komi or (0.5 if int(handicap) else 6.5)),
    )
    winner, _, result = header.get("winner", "").partition(",")
    if winner in {"B", "W"}:
        game.result = winner + "+" + ("R" if result == "C" else result)
    origin = header.get("coordinatetype", "").upper()
    if origin not in {"", "IGS", "JPN"}:
        raise RecordError
    setup = []
    for line in data:
        coords, player, number, *_ = line.upper().split(",")
        color = {"B": BLACK, "W": WHITE}[player[0]]
        point = None
        if coords not in {"YA", "ZZ"}:
            col, row = coords
            x, y = ord(col) - ord("A"), ord(row) - ord("A")
            point = _point(x, game.size - 1 - y if origin == "IGS" else y, game.size)
        if int(number) == 0 and point is not None and not game.moves:
            setup.append((color, point))
        elif int(number) > 0:
            game.moves.append((color, point))
        else:
            raise RecordError
    game.initial_stones = tuple(setup)
    return game


_CONVERTERS = {"gib": _gib, "ngf": _ngf, "ugf": _ugf, "ugi": _ugf}
EXTENSIONS = {"sgf", *_CONVERTERS}


def import_text(raw: bytes, extension: str) -> str:
    if extension != "sgf":
        convert = _CONVERTERS[extension]
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            if convert is _ugf:
                text = raw.decode("cp932")
            elif b"GIBOKIND=China" in raw or raw.startswith(b"GI"):
                text = raw.decode("gb18030")
            else:
                text = raw.decode("cp949")
        game = convert([line.strip() for line in text.splitlines()])
        if not game.moves or not 2 <= game.size <= 19:
            raise RecordError
        game.initial_player = game.moves[0][0]
        raw = game.to_sgf(converted=True).encode()
    return validate_import(raw)[1]
