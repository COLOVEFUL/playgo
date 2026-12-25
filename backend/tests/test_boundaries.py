"""角色约束按 Python 语法检查，忽略类型检查专用导入。"""

import ast
from graphlib import TopologicalSorter
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src/playgo"
DOMAIN = {"game", "rules", "game_options", "errors"}


def dependencies(tree):
    if isinstance(tree, ast.If) and ast.unparse(tree.test) in {
        "TYPE_CHECKING",
        "typing.TYPE_CHECKING",
    }:
        return
    if isinstance(tree, ast.Import):
        yield from (n.name for n in tree.names)
    elif isinstance(tree, ast.ImportFrom):
        name = tree.module or ""
        if tree.level:
            name = "playgo." + name if name else "playgo"
        if name == "playgo":
            yield from ("playgo." + n.name for n in tree.names)
        else:
            yield name
    for child in ast.iter_child_nodes(tree):
        yield from dependencies(child)


def test_python_dependency_directions():
    graph = {}
    for path in sorted(SRC.rglob("*.py")):
        name = ".".join(path.relative_to(SRC).with_suffix("").parts)
        tree = ast.parse(path.read_text("utf-8"))
        imports = set(dependencies(tree))
        inside = {n.removeprefix("playgo.") for n in imports if n.startswith("playgo.")}
        if name not in {"main", "__main__"}:
            assert "main" not in inside, name
        if name in DOMAIN:
            assert inside <= DOMAIN, (name, inside - DOMAIN)
            assert not {i.split(".")[0] for i in imports}.intersection(
                {"fastapi", "starlette", "subprocess", "sqlite3", "pydantic"}
            ), name
        if not name.startswith("api.") and name != "main":
            assert not any(n == "api" or n.startswith("api.") for n in inside), name
        if name.startswith("api.") or name in {"main", "lifecycle", "application"}:
            for n in ast.walk(tree):
                if isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Store):
                    assert n.attr not in {
                        "game",
                        "revision",
                        "ai_thinking",
                        "to_play",
                        "dead_stones",
                    }, (name, n.lineno)
                if (
                    isinstance(n, ast.Call)
                    and isinstance(n.func, ast.Attribute)
                    and n.func.attr
                    in {
                        "play",
                        "tick",
                        "undo",
                        "resign",
                        "pass_move",
                        "confirm_score",
                        "enter_scoring",
                        "set_dead_stones",
                        "resume",
                        "request_scoring",
                    }
                ):
                    assert ast.unparse(n.func.value).endswith("sessions"), (name, n.lineno)
        graph[name] = inside
    list(TopologicalSorter(graph).static_order())
