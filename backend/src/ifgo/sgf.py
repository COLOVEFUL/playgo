"""SGF 棋谱读写（FF[4]，中国规则）。"""

from __future__ import annotations

import codecs
import math
import os
import re
import tempfile
from dataclasses import dataclass, field
from datetime import datetime
from typing import TYPE_CHECKING

from pydantic import BaseModel, ConfigDict, Field

from ifgo.errors import RecordError
from ifgo.game_options import result_string  # noqa: F401
from ifgo.rules import BLACK, WHITE, Board, IllegalMove, InitialStones

if TYPE_CHECKING:
    from pathlib import Path

    from ifgo.game import GameSession

_SGF_COL = "abcdefghijklmnopqrs"  # 19 路（SGF 坐标不跳 I，a-s 连续）
_PROPERTY = re.compile(r"[A-Za-z]+")


def to_sgf_coords(point: int | None, size: int = 19) -> str:
    """内部坐标 → SGF。pass 为空串。SGF 的 y 从顶部数。"""
    if point is None:
        return ""
    x, y = point % size, point // size
    return _SGF_COL[x] + _SGF_COL[y]


def from_sgf_coords(s: str, size: int = 19) -> int | None:
    s = s.strip()
    if s in {"", "tt"} or s.lower() == "pass":
        return None
    if len(s) != 2 or any(c not in _SGF_COL[:size] for c in s):
        msg = "SGF坐标越界"
        raise ValueError(msg)
    x, y = _SGF_COL.index(s[0]), _SGF_COL.index(s[1])
    return y * size + x


@dataclass
class SgfGame:
    size: int = 19
    komi: float = 7.5
    rule: str = "Chinese"
    black_name: str = "Black"
    white_name: str = "White"
    date: str = ""
    result: str = ""
    main_time: int = 1800
    byo_seconds: int = 60
    byo_periods: int = 3
    moves: list[tuple[int, int | None]] = field(default_factory=list)  # (color, point)
    time_left: list[float] = field(default_factory=list)  # 每手后剩余秒
    initial_stones: InitialStones = ()
    initial_player: int = BLACK
    handicap: int = 0
    from_fox: bool = False
    player_color: int | None = None

    def to_sgf(self, *, converted: bool = False) -> str:
        props = [
            f"GM[1]FF[4]CA[UTF-8]SZ[{self.size}]",
            f"KM[{self.komi}]",
            f"PB[{_esc(self.black_name)}]PW[{_esc(self.white_name)}]",
            f"RE[{_esc(self.result or '?')}]",
        ]
        if self.rule:
            props.append(f"RU[{_esc(self.rule)}]")
        if self.date or not converted:
            props.append(f"DT[{_esc(self.date) or datetime.now().strftime('%Y-%m-%d')}]")
        if not converted:
            props.append(f"TM[{self.main_time}]OT[{self.byo_seconds}x{self.byo_periods}]CP[IfGo]")
            if self.player_color in (BLACK, WHITE):
                props.append("IGHC[B]" if self.player_color == BLACK else "IGHC[W]")
        props.extend(self._setup_props())
        nodes = []
        for i, (color, point) in enumerate(self.moves):
            tag = "B" if color == BLACK else "W"
            node = f";{tag}[{to_sgf_coords(point, self.size)}]"
            if i < len(self.time_left):
                t = self.time_left[i]
                if t >= 0:
                    node += f"BL[{t:.0f}]" if color == BLACK else f"WL[{t:.0f}]"
            nodes.append(node)
        return "(;" + "".join(props) + "".join(nodes) + ")"

    def _setup_props(self) -> list[str]:
        props = [f"HA[{self.handicap}]"] if self.handicap else []
        for tag, color in (("AB", BLACK), ("AW", WHITE)):
            points = [to_sgf_coords(p, self.size) for c, p in self.initial_stones if c == color]
            if points:
                props.append(tag + "".join(f"[{p}]" for p in points))
        if self.initial_stones or self.initial_player == WHITE:
            props.append("PL[W]" if self.initial_player == WHITE else "PL[B]")
        return props


def _esc(s: str) -> str:
    return s.replace("\\", "\\\\").replace("]", "\\]")


class _SgfReader:
    """顺序解析属性与树结构；评论中的括号/伪着法不参与结构解析。"""

    def __init__(self, text: str) -> None:
        self.text = text.lstrip("\ufeff")
        self.pos = 0
        self.root_spans: dict[str, tuple[int, int]] = {}

    def peek(self) -> str:
        while self.pos < len(self.text) and self.text[self.pos].isspace():
            self.pos += 1
        return self.text[self.pos : self.pos + 1]

    def value(self) -> str:
        self.pos += 1  # [
        out = []
        while self.pos < len(self.text):
            char = self.text[self.pos]
            self.pos += 1
            if char == "]":
                return "".join(out)
            if char == "\\":
                if self.pos >= len(self.text):
                    break
                char = self.text[self.pos]
                self.pos += 1
                if char in "\r\n":
                    if char == "\r" and self.text[self.pos : self.pos + 1] == "\n":
                        self.pos += 1
                    continue
            out.append(char)
        msg = "SGF属性未闭合"
        raise ValueError(msg)

    def node(self, *, root: bool = False, probe: bool = False) -> dict[str, list[str]]:
        props: dict[str, list[str]] = {}
        while self.peek() and self.peek() not in ";()":
            name = _PROPERTY.match(self.text, self.pos)
            if not name:
                raise RecordError
            self.pos = name.end()
            # 旧版 SGF 的 PlayerBlack、Black 等名称只取大写字母。
            key = "".join(c for c in name[0] if c.isupper()) or name[0].upper()
            if self.peek() != "[":
                msg = "SGF属性格式错误"
                raise ValueError(msg)
            # 野狐等导出器会重复 AP，标记和摆子也可能分开写。着法、贴目等不能有歧义。
            values = props.setdefault(key, [])
            while self.peek() == "[":
                start = self.pos
                values.append(self.value())
                if root and key in {"CA", "KM"}:
                    self.root_spans[key] = (start, self.pos)
            if key in {"B", "W", "CA", "GM", "SZ", "KM", "HA", "PL"} and len(values) != 1:
                msg = "SGF单值属性重复"
                raise ValueError(msg)
            if probe and key == "CA":
                break
        return props

    def charset(self) -> str:
        # 只探测第一盘根节点，不能把注释、旁支或后续棋谱中的 CA 当作文件编码。
        if self.peek() != "(":
            return ""
        self.pos += 1
        if self.peek() != ";":
            return ""
        self.pos += 1
        return self.node(probe=True).get("CA", [""])[0].strip()

    def mainline(self) -> list[dict[str, list[str]]]:
        stack: list[dict] = []
        nodes = []
        roots = 0
        while char := self.peek():
            self.pos += 1
            if char == "(":
                if stack and not stack[-1]["nodes"]:
                    msg = "SGF分支缺少根节点"
                    raise ValueError(msg)
                selected = (
                    roots == 0 if not stack else stack[-1]["selected"] and not stack[-1]["children"]
                )
                if stack:
                    stack[-1]["children"] += 1
                else:
                    roots += 1
                stack.append({"selected": selected, "nodes": 0, "children": 0})
            elif char == ";" and stack and not stack[-1]["children"]:
                node = self.node(root=not nodes)
                stack[-1]["nodes"] += 1
                if stack[-1]["selected"]:
                    nodes.append(node)
            elif char == ")" and stack and stack[-1]["nodes"]:
                stack.pop()
            else:
                msg = "SGF树结构错误"
                raise ValueError(msg)
        if stack or not nodes:
            msg = "SGF棋谱不完整"
            raise ValueError(msg)
        return nodes


def _decode(raw: bytes) -> str:
    """BOM 优先；无 BOM 时先探测真正的根 CA，不能在多字节编码上预解析整棵树。"""
    if raw.startswith((codecs.BOM_UTF32_LE, codecs.BOM_UTF32_BE)):
        return raw.decode("utf-32")
    if raw.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return raw.decode("utf-16")
    if raw.startswith(codecs.BOM_UTF8):
        return raw.decode("utf-8-sig")

    try:
        charset = _SgfReader(raw.decode("latin-1")).charset()
    except (ValueError, RecordError):
        # GBK/Big5 等的尾字节也可能是 ] 或 \，必须在解码后再判断语法。
        charset = _SgfReader(raw.decode("gb18030", errors="replace")).charset()
    if charset:
        codec = codecs.lookup(charset).name
        if codec in {"gb2312", "gbk", "gb18030"}:
            return raw.decode("gb18030")
        if codec not in {"utf-8", "utf-8-sig", "ascii"}:
            # CA 只接受文本字符集，不能借 Python 的转义等转换器改变棋谱结构。
            if not codec.startswith(("big5", "cp", "euc", "iso", "koi8", "mac-", "shift_jis")):
                raise RecordError
            return raw.decode(codec)
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("gb18030")


def parse_sgf(text: str | bytes) -> SgfGame:
    """棋谱库与上传共用解码及解析，取第一盘棋的第一主变。"""
    reader = _SgfReader(_decode(text) if isinstance(text, bytes) else text)
    return _game_from_nodes(reader.mainline())


def _board_size(value: str) -> int:
    width, sep, height = value.partition(":")
    size = int(width)
    if not 2 <= size <= 19 or (sep and int(height) != size):
        msg = "SGF棋盘尺寸不支持"
        raise ValueError(msg)
    return size


def _komi(value: str, handicap: int, *, from_fox: bool) -> float:
    value = value.strip().replace(",", ".")
    komi = float(value) if value else (0.5 if handicap else 7.5)
    if not math.isfinite(komi):
        msg = "SGF贴目无效"
        raise ValueError(msg)
    # 野狐的数子法以百分之一子、数目法以百分之一目存储。只转换已知的野狐值。
    if from_fox:
        if handicap and komi == 0:
            return 0.5
        return {375: 7.5, 325: 6.5, 750: 7.5, 650: 6.5}.get(komi, komi)
    return komi


def _setup_points(value: str, size: int) -> list[int]:
    """摆子支持单点及 FF[4] 的矩形压缩写法，例如 aa:bc。"""
    start, sep, end = value.partition(":")
    a = from_sgf_coords(start, size)
    b = from_sgf_coords(end, size) if sep else a
    if a is None or b is None or a % size > b % size or a // size > b // size:
        msg = "SGF摆子坐标无效"
        raise ValueError(msg)
    return [
        y * size + x for y in range(a // size, b // size + 1) for x in range(a % size, b % size + 1)
    ]


def _initial_position(nodes: list[dict[str, list[str]]], game: SgfGame) -> None:
    stones: dict[int, int] = {}
    player = None
    started = False
    for node in nodes:
        if node.keys() & {"AB", "AW", "AE", "PL"}:
            if started:
                # 中途改盘无法作为开局摆子传给引擎，不能丢掉这些属性后继续复盘。
                raise RecordError(code="record.unsupported_sgf")
            _apply_setup(node, stones, game.size)
            if "PL" in node:
                player = {"B": BLACK, "W": WHITE}.get(node["PL"][0].strip().upper())
                if player is None:
                    raise RecordError
        if "B" in node or "W" in node:
            started = True
    # HA 本身不能确定摆放位置，不猜星位。部分棋站用 HA[1] 表示让先。
    if game.handicap >= 2 and list(stones.values()).count(BLACK) != game.handicap:
        raise RecordError(code="record.unsupported_sgf")
    if game.moves and player and game.moves[0][0] != player:
        raise RecordError
    game.initial_stones = tuple((color, point) for point, color in sorted(stones.items()))
    default = WHITE if game.handicap >= 2 else BLACK
    game.initial_player = game.moves[0][0] if game.moves else player or default


def _apply_setup(node: dict[str, list[str]], stones: dict[int, int], size: int) -> None:
    changes: dict[int, int] = {}
    for tag, color in (("AB", BLACK), ("AW", WHITE), ("AE", 0)):
        for value in node.get(tag, []):
            for point in _setup_points(value, size):
                if changes.setdefault(point, color) != color:
                    raise RecordError
    for point, color in changes.items():
        if color:
            stones[point] = color
        else:
            stones.pop(point, None)


def _player_color(root: dict[str, list[str]]) -> int | None:
    # 私有属性仅与对应的本机出谱标记成对使用，旧谱无需改写。
    if "IGHC" in root and "PGHC" in root:
        return None
    for product, key in (("IfGo", "IGHC"), ("PlayGo", "PGHC")):
        if root.get("CP") == [product]:
            if root.get(key) == ["B"]:
                return BLACK
            if root.get(key) == ["W"]:
                return WHITE
    return None


def _game_from_nodes(nodes: list[dict[str, list[str]]]) -> SgfGame:
    root = nodes[0]
    if root.get("GM", ["1"])[0].strip() != "1":
        raise RecordError(code="record.unsupported_sgf")
    if "CA" in root and not root["CA"][0].strip():
        raise RecordError
    handicap = int(root.get("HA", ["0"])[0].strip() or "0")
    if handicap < 0:
        raise RecordError
    from_fox = any(ap.partition(":")[0].strip().lower() == "foxwq" for ap in root.get("AP", []))
    g = SgfGame(
        size=_board_size(root.get("SZ", ["19"])[0]),
        komi=_komi(root.get("KM", [""])[0], handicap, from_fox=from_fox),
        handicap=handicap,
        from_fox=from_fox,
        player_color=_player_color(root),
        rule=root.get("RU", ["Chinese"])[0],
        black_name=root.get("PB", ["Black"])[0],
        white_name=root.get("PW", ["White"])[0],
        date=root.get("DT", [""])[0],
        result=root.get("RE", [""])[0],
    )
    for props in nodes:
        if "B" in props and "W" in props:
            raise RecordError
        for tag, color in (("B", BLACK), ("W", WHITE)):
            if tag in props:
                g.moves.append((color, from_sgf_coords(props[tag][0], g.size)))
    _initial_position(nodes, g)
    _check_moves(g)
    return g


def _check_moves(game: SgfGame) -> None:
    board = Board(
        game.size, game.komi, initial_stones=game.initial_stones, initial_player=game.initial_player
    )
    try:
        for color, point in game.moves:
            board.play(color, point)
    except IllegalMove as exc:
        raise RecordError from exc


def validate_import(raw: bytes) -> tuple[SgfGame, str]:
    """校验主变并将副本转为 UTF-8，保留评论、其他属性及分支。"""
    reader = _SgfReader(_decode(raw))
    nodes = reader.mainline()
    game = _game_from_nodes(nodes)
    # 仅替换真实的根属性，倒序应用防止插入后下标错位。
    text = reader.text
    insert = text.index(";") + 1
    spans = reader.root_spans
    edits = [(*spans["CA"], "[UTF-8]")] if "CA" in spans else [(insert, insert, "CA[UTF-8]")]
    komi = nodes[0].get("KM", [""])[0].strip()
    if "KM" in spans and (not komi or "," in komi or float(komi) != game.komi):
        edits.append((*spans["KM"], f"[{game.komi}]"))
    for start, end, replacement in sorted(edits, reverse=True):
        text = text[:start] + replacement + text[end:]
    return game, text


class RecordFile(BaseModel):
    """在存谱之前固定目标和内容，跨天或重启重试时不重新编号。"""

    model_config = ConfigDict(strict=True, frozen=True, extra="forbid")
    day: str = Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
    filename: str = Field(pattern=r"^[0-9]+-[0-9A-Za-z+.-]+\.sgf$")
    content: str = Field(min_length=1)

    @classmethod
    def prepare(cls, game: SgfGame, folder: Path) -> RecordFile:
        day = game.date or datetime.now().strftime("%Y-%m-%d")
        directory = folder / day
        tag = (game.result or "unknown").replace(",", "-")
        try:
            seq = len(list(directory.glob("*.sgf"))) + 1
            while (directory / f"{seq:03d}-{tag}.sgf").exists():
                seq += 1
        except OSError:
            # 日期目录暂不可读时仍需能在库根目录保存待写结果。
            seq = 1
        return cls(day=day, filename=f"{seq:03d}-{tag}.sgf", content=game.to_sgf())


def save_record(g: SgfGame | RecordFile, records_dir: Path) -> Path:
    """同目录原子发布完整 SGF；重试只接受内容一致的同名文件。"""
    record = g if isinstance(g, RecordFile) else RecordFile.prepare(g, records_dir)
    folder = records_dir / record.day
    if not folder.resolve().is_relative_to(records_dir.resolve()):
        raise OSError
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / record.filename
    data = record.content.encode("utf-8")
    if path.exists():
        if path.is_symlink() or path.read_bytes() != data:
            raise FileExistsError(path)
        return path
    with tempfile.NamedTemporaryFile(dir=folder, delete=False) as f:
        tmp = folder / f.name
        try:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        except OSError:
            f.close()
            tmp.unlink(missing_ok=True)
            raise
    try:
        if os.name == "nt":
            tmp.rename(path)  # Windows 的 rename 拒绝覆盖目标。
        else:
            os.link(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
    return path


def list_records(records_dir: Path) -> list[dict]:
    """棋谱库列表（新在前）。"""
    out = []
    for f in sorted(records_dir.rglob("*.[sS][gG][fF]"), reverse=True):
        try:
            g = parse_sgf(f.read_bytes())
        except (OSError, ValueError, LookupError, RecordError):
            continue
        out.append(
            {
                "file": f.relative_to(records_dir).as_posix(),
                "date": g.date,
                "black": g.black_name,
                "white": g.white_name,
                "result": g.result,
                "moves": len(g.moves),
                "size": g.size,
                "komi": g.komi,
            }
        )
    return out


def from_session(game: GameSession) -> SgfGame:
    cfg = game.cfg
    names = {
        BLACK: cfg.black_name,
        WHITE: cfg.white_name,
    }
    ai_color = cfg.ai_color()
    if ai_color:
        names[ai_color] = f"KataGo ({cfg.difficulty}, {cfg.ai_style})"
    return SgfGame(
        size=game.board.size,
        komi=cfg.komi,
        black_name=names[BLACK],
        white_name=names[WHITE],
        date=datetime.now().strftime("%Y-%m-%d"),
        result=(game.result or {}).get("sgf_result", "?"),
        main_time=cfg.time.main_seconds,
        byo_seconds=cfg.time.byo_seconds,
        byo_periods=cfg.time.byo_periods,
        moves=[(m.color, m.point) for m in game.moves],
        time_left=[m.clock_left for m in game.moves],
        initial_stones=cfg.initial_stones,
        initial_player=cfg.initial_player,
        player_color=cfg.human_color if cfg.mode == "ai" else None,
    )
