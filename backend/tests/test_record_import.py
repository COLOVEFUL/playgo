"""外部棋谱导入：解析主变、编码、合法性、隔离存储与结构化错误。"""

import asyncio

import pytest
from fastapi import HTTPException, Request

from ifgo import main, settings
from ifgo.game import GameConfig, GameSession
from ifgo.rules import BLACK, WHITE
from ifgo.sgf import parse_sgf, validate_import


def request_for(*chunks):
    iterator = iter(chunks)

    async def receive():
        chunk = next(iterator, None)
        return {"type": "http.request", "body": chunk or b"", "more_body": chunk is not None}

    return Request({"type": "http", "method": "POST", "path": "/api/records/import"}, receive)


@pytest.mark.parametrize("size", [9, 11, 13, 19])
def test_import_preserves_comments_first_mainline_and_current_game(tmp_path, monkeypatch, size):
    monkeypatch.setattr(settings, "RECORDS_DIR", tmp_path)
    app_state = main.AppState()
    app_state.sessions.game = GameSession(GameConfig())
    monkeypatch.setattr(main, "state", app_state)
    raw = (
        rf"(;GM[1]SZ[{size}]KM[6.5]PB[黑\]方]PW[白方]C[评论 ;B[hh\] (不应落子)]"
        r" ;B[aa](;W[bb];B[])(;W[cc]))"
    ).encode()

    async def scenario():
        current = app_state.game
        first = await main.import_record(request_for(raw[:30], raw[30:]), "../../同名.SGF")
        second = await main.import_record(request_for(raw), "../../同名.SGF")
        assert first["file"] != second["file"]
        assert first["file"].startswith("imported/")
        saved = (tmp_path / first["file"]).read_text(encoding="utf-8")
        assert "不应落子" in saved
        assert ";W[cc]" in saved
        game = parse_sgf(saved)
        assert game.black_name == "黑]方"
        assert game.moves == [(BLACK, 0), (WHITE, size + 1), (BLACK, None)]
        detail = await main.record_detail(first["file"])
        assert detail["size"] == size
        assert detail["komi"] == 6.5
        assert [record["size"] for record in await main.records()] == [size, size]
        assert app_state.game is current
        assert not app_state.reviews.active  # 打开复盘后才自动分析，导入不改对局或调度引擎

    asyncio.run(scenario())


@pytest.mark.parametrize("source", ["CP[IfGo]IGHC[B]", "CP[PlayGo]PGHC[B]"])
def test_import_never_sets_local_player_color(tmp_path, monkeypatch, source):
    monkeypatch.setattr(settings, "RECORDS_DIR", tmp_path)
    monkeypatch.setattr(main, "state", main.AppState())
    raw = f"(;SZ[9]{source};B[aa])".encode()

    async def run():
        reply = await main.import_record(request_for(raw), "trial.sgf")
        assert (await main.record_detail(reply["file"]))["player_color"] is None
        assert source in (tmp_path / reply["file"]).read_text("utf-8")

    asyncio.run(run())


@pytest.mark.parametrize("encoding", ["utf-8", "gb18030", "gbk"])
def test_import_encoding_roundtrip_and_escaped_values(encoding):
    text = f"(;CA[{encoding}]SZ[19]PB[黑方]PW[白方]C[CA[GBK\\]保留评论];B[pd];W[tt])"
    game, saved = validate_import(text.encode(encoding))
    assert game.black_name == "黑方"
    assert game.moves[-1] == (WHITE, None)
    assert "CA[UTF-8]" in saved
    assert "CA[GBK\\]保留评论" in saved
    assert validate_import(saved.encode("utf-8"))[0].moves == game.moves


@pytest.mark.parametrize("encoding", ["utf-8-sig", "gb18030"])
def test_import_without_encoding_declaration(encoding):
    game, saved = validate_import("(;PB[黑方];B[aa])".encode(encoding))
    assert game.black_name == "黑方"
    assert "CA[UTF-8]" in saved


@pytest.mark.parametrize(
    ("text", "code"),
    [
        ("not an sgf", "record.invalid_sgf"),
        ("(;B[aa]", "record.invalid_sgf"),
        ("(;SZ[9];B[ss])", "record.invalid_sgf"),
        ("(;KM[nan];B[aa])", "record.invalid_sgf"),
        ("(;SZ[26];B[aa])", "record.invalid_sgf"),
        ("(;B[aa];W[aa])", "record.invalid_sgf"),
        ("(;B[a])", "record.invalid_sgf"),
        ("(;CA[unknown-charset];B[aa])", "record.invalid_sgf"),
        ("(;CA[unicode_escape];B[aa])", "record.invalid_sgf"),
        ("(;CA[];B[aa])", "record.invalid_sgf"),
        ("(;B[aa][bb])", "record.invalid_sgf"),
        ("(;GM[2];B[aa])", "record.unsupported_sgf"),
        ("(;HA[2];W[aa])", "record.unsupported_sgf"),
        ("(;HA[2]AB[dd];W[aa])", "record.unsupported_sgf"),
        ("(;SZ[9:13];W[aa])", "record.invalid_sgf"),
        ("(;PL[W];B[aa])", "record.invalid_sgf"),
        ("(;AB[dd]AW[dd];W[aa])", "record.invalid_sgf"),
        ("(;AB[dd];W[dd])", "record.invalid_sgf"),
        ("(;AB[tt])", "record.invalid_sgf"),
        ("(;AB[cc:aa])", "record.invalid_sgf"),
        ("(;B[aa];AB[dd])", "record.unsupported_sgf"),
        ("(;B[aa];PL[B])", "record.unsupported_sgf"),
        ("(;B[aa]B[bb])", "record.invalid_sgf"),
        ("(;B[aa]W[bb])", "record.invalid_sgf"),
        ("(;KM[7.5]KM[6.5])", "record.invalid_sgf"),
        ("(;SZ[9]SZ[19])", "record.invalid_sgf"),
        ("(;CA[UTF-8]CA[GBK])", "record.invalid_sgf"),
    ],
)
def test_invalid_import_writes_nothing(tmp_path, monkeypatch, text, code):
    monkeypatch.setattr(settings, "RECORDS_DIR", tmp_path)
    with pytest.raises(HTTPException) as exc:
        asyncio.run(main.import_record(request_for(text.encode()), "test.sgf"))
    assert exc.value.status_code == 400
    assert exc.value.detail == {"code": code, "args": {}}
    assert not list(tmp_path.rglob("*"))


def test_import_size_limit_is_enforced_across_chunks(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "RECORDS_DIR", tmp_path)
    monkeypatch.setattr(settings, "RECORD_IMPORT_MAX_BYTES", 16)
    with pytest.raises(HTTPException) as exc:
        asyncio.run(main.import_record(request_for(b"1234567890", b"1234567890"), "test.sgf"))
    assert exc.value.status_code == 413
    assert isinstance(exc.value.detail, dict)
    assert exc.value.detail["code"] == "record.too_large"
    assert not list(tmp_path.rglob("*"))


def test_import_rejects_wrong_extension(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "RECORDS_DIR", tmp_path)
    with pytest.raises(HTTPException) as exc:
        asyncio.run(main.import_record(request_for(b"(;B[aa])"), "test.txt"))
    assert exc.value.detail == {"code": "record.bad_extension", "args": {}}
    assert not list(tmp_path.rglob("*"))


def test_parser_chooses_first_game_and_handles_escaped_backslash():
    game = parse_sgf(r"(;PB[Black\\Name];B[aa](;W[bb])(;W[cc]))(;PB[Other];B[dd])")
    assert game.black_name == "Black\\Name"
    assert game.moves == [(BLACK, 0), (WHITE, 20)]


def test_fox_import_and_existing_record_use_same_parser(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "RECORDS_DIR", tmp_path)
    raw = (
        "(;GM[1]FF[4]\r\nSZ[19]\r\nGN[]\r\nDT[2026-12-15]\r\nPB[黑方]\r\nPW[白方]\r\n"
        "KM[375]HA[0]RU[Chinese]AP[GNU Go:3.8]RN[3]RE[W+R]TM[300]TC[3]TT[30]AP[foxwq]RL[0]\r\n"
        r"C[KM[375\]保留]C[第二条];B[qd];W[pp](;B[dd])(;B[qq]))"
    ).encode()
    source = tmp_path / "[黑方]vs[白方].SGF"
    source.write_bytes(raw)
    response = asyncio.run(main.import_record(request_for(raw), source.name))
    stored = (tmp_path / response["file"]).read_bytes()
    assert b"KM[7.5]" in stored
    assert b"\r\r\n" not in stored
    assert rb"C[KM[375\]" in stored
    assert b"(;B[qq])" in stored
    records = asyncio.run(main.records())
    assert len(records) == 2
    for record in records:
        detail = asyncio.run(main.record_detail(record["file"]))
        assert detail["black"] == "黑方"
        assert detail["white"] == "白方"
        assert detail["komi"] == record["komi"] == 7.5
        assert detail["result"] == "W+R"
        assert [m["point"] for m in detail["moves"]] == [73, 300, 60]
    assert source.read_bytes() == raw


@pytest.mark.parametrize(
    ("header", "komi"),
    [
        ("AP[FoxWQ:1.0]KM[650]", 6.5),
        ("AP[foxwq]KM[750]", 7.5),
        ("AP[foxwq]KM[6.5]", 6.5),
        ("AP[foxwq]KM[0]", 0),
        ("AP[foxwq]HA[1]KM[0]", 0.5),
        ("HA[1]KM[0]", 0),
        ("AP[Other]KM[375]", 375),
        (r"C[AP[foxwq\]]KM[375]", 375),
        ("AP[Other]AP[Editor]KM[6,5]", 6.5),
        ("AP[Other]HA[1]KM[]", 0.5),
    ],
)
def test_only_convert_known_fox_komi(header, komi):
    game, saved = validate_import(f"(;{header};B[aa])".encode())
    assert game.komi == parse_sgf(saved).komi == komi


@pytest.mark.parametrize(
    ("charset", "name"),
    [("Big5", "棋譜"), ("Shift_JIS", "表"), ("EUC-KR", "바둑"), ("GBK", "乗")],
)
def test_multibyte_charset_with_sgf_delimiters(charset, name):
    raw = f"(;CA[{charset}]PB[{name}];B[aa])".encode(charset)
    game, saved = validate_import(raw)
    assert game.black_name == name
    assert parse_sgf(saved.encode()) == game


@pytest.mark.parametrize("charset", ["utf-8-sig", "utf-16", "utf-32", "gb18030"])
def test_legacy_sgf_and_square_size(charset):
    raw = "(;FF[3]SiZe[9:9]PlayerBlack[黑棋];Black[ aa ];White[tt])".encode(charset)
    game, saved = validate_import(raw)
    assert game.size == 9
    assert game.black_name == "黑棋"
    assert game.moves == [(BLACK, 0), (WHITE, None)]
    assert parse_sgf(saved) == game


def test_opening_setup_rectangle_and_player_to_move():
    game, saved = validate_import(b"(;SZ[9]AB[aa:ab]AB[cc]AW[ii];AE[aa]PL[W];W[aa];B[])")
    assert game.initial_stones == ((BLACK, 9), (BLACK, 20), (WHITE, 80))
    assert game.initial_player == WHITE
    assert game.moves == [(WHITE, 0), (BLACK, None)]
    assert parse_sgf(saved) == game
    assert parse_sgf(game.to_sgf()).initial_stones == game.initial_stones
    assert validate_import(b"(;PL[W])")[0].initial_player == WHITE
    assert validate_import(b"(;HA[2]AB[dd][pp];W[aa])")[0].initial_player == WHITE


@pytest.mark.parametrize(
    ("filename", "raw", "start", "moves", "winner"),
    [
        (
            "test.GIB",
            (
                "\\[GIBOKIND=China\\]\n\\[GAMEBLACKNAME=黑棋 (3D)\\]\n"
                "\\[GAMEWHITENAME=白棋\\]\n\\[GAMEINFOMAIN=GONGJE:65,GRLT:3\\]\n"
                "\\[GAMETAG=C2024:02:03:12:30\\]\nINI 0 1 3 &4\nSTO 0 2 2 15 15\nSTO 0 3 1 9 9\n"
            ).encode("gb2312"),
            {60, 72, 288},
            [(WHITE, 300), (BLACK, 180)],
            "B+R",
        ),
        (
            "test.ngf",
            "\n19\n白棋 2D\n黑棋 1D\n\n0\n0\n6\n20240203\n5\nWhite wins by 1.5!\n2\n"
            "PMABBREER\nPMACWEEEE".encode(),
            set(),
            [(BLACK, 73), (WHITE, 60)],
            "W+1.5",
        ),
        (
            "old.ngf",
            (
                "GI棋局\nGI黑棋\nGI白棋\nGI\nGI\nGI2024-2-3\nGI19\nGI0\nGI0\nGI6\nGI2\n"
                "PMABBREER\nPMACWEEEE\nGI1\nIDB[2] 白中盘胜"
            ).encode("gbk"),
            set(),
            [(BLACK, 73), (WHITE, 60)],
            "W+R",
        ),
        (
            "test.ugi",
            (
                "[Header]\nPlayerB=黑棋\nPlayerW=白棋\nSize=19\nHdcp=2,6.5\n"
                "CoordinateType=IGS\nDate=2024/02/03\nWinner=W,C\n[Data]\n"
                "DD,B1,0,0\nPP,B1,0,0\nQA,W1,1,0\nYA,B1,2,0\n[ReviewNode]\nAA,B1,1,0"
            ).encode(),
            {72, 288},
            [(WHITE, 358), (BLACK, None)],
            "W+R",
        ),
        (
            "test.ugf",
            (
                "[Header]\nPlayerB=黑棋\nPlayerW=白棋\nSize=19\nHdcp=0,6.5\n"
                "CoordinateType=JPN\nDate=2024/02/03\nWinner=B,T\n[Data]\nQA,B1,1,0\nZZ,W1,2,0"
            ).encode(),
            set(),
            [(BLACK, 16), (WHITE, None)],
            "B+T",
        ),
    ],
)
def test_convert_other_formats(tmp_path, monkeypatch, *, filename, raw, start, moves, winner):
    monkeypatch.setattr(settings, "RECORDS_DIR", tmp_path)
    result = asyncio.run(main.import_record(request_for(raw), filename))
    assert result["file"].endswith(".sgf")
    stored = (tmp_path / result["file"]).read_bytes()
    assert b"CA[UTF-8]" in stored
    assert b"CP[IfGo]" not in stored
    game, _ = validate_import(stored)
    assert (game.black_name, game.white_name) == ("黑棋", "白棋")
    assert game.komi == 6.5
    assert game.date == "2024-02-03"
    assert game.result == winner
    assert game.moves == moves
    assert game.initial_player == moves[0][0]
    assert set(game.initial_stones) == {(BLACK, p) for p in start}


@pytest.mark.parametrize(
    ("filename", "raw"),
    [
        ("empty.gib", b"INI 0 1 0 &4"),
        ("short.ngf", b"PMABBREER"),
        ("bad.gib", b"STO 0 2 1 19 1"),
        ("bad.ugf", b"[Header]\nSize=9\n[Data]\nCC,B1,1,0\nCC,W1,2,0"),
        ("bad.ugi", b"[Header]\nSize=19\n[Data]\nAA,X1,1,0"),
    ],
)
def test_invalid_conversions_write_nothing(tmp_path, monkeypatch, filename, raw):
    monkeypatch.setattr(settings, "RECORDS_DIR", tmp_path)
    with pytest.raises(HTTPException) as exc:
        asyncio.run(main.import_record(request_for(raw), filename))
    assert exc.value.status_code == 400
    assert exc.value.detail == {"code": "record.invalid_sgf", "args": {}}
    assert not list(tmp_path.iterdir())
