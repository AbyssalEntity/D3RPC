#!/usr/bin/env python3
"""Check the bot against the mod's exact sheet JSON fixtures.

The C++ test pins the exact JSON text the mod's sheet builder makes. This test
reads those two fixtures from tests/sheet_json_test.cpp, feeds them to the bot's
sheet_of(), and checks that the bot takes them. It also checks that board_test.py
keeps the same v2 fixture, and that a newer sheet version with extra fields is
read with the version 2 layout instead of being refused.
"""
import ast
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "bot"))
import board  # noqa: E402


def cpp_fixture(text, marker):
    start = text.index(marker)
    body_start = text.index("szJson,", start) + len("szJson,")
    end = text.index(");", body_start)
    block = text[body_start:end]
    parts = []
    for literal in re.findall(r'"((?:\\.|[^"\\])*)"', block):
        parts.append(json.loads('"' + literal + '"'))
    value = "".join(parts)
    json.loads(value)          # must be valid JSON
    return value


def main():
    cpp = (ROOT / "tests" / "sheet_json_test.cpp").read_text(encoding="utf-8")
    v2_text = cpp_fixture(cpp, '"the exact sheet v2 JSON"')
    basic_text = cpp_fixture(cpp, '"the exact JSON the bot takes"')

    basic = board.sheet_of(json.loads(basic_text))
    if not basic or basic["hero"] != "Kadala" or basic["damage"] != 4270000:
        raise SystemExit("FAIL: the bot refused the mod's basic sheet JSON")
    if basic["items"] != [
            {"slot": "Head", "name": "Mask of the Searing Sky"},
            {"slot": "Right Hand", "name": "The Furnace"}]:
        raise SystemExit("FAIL: the bot read the basic sheet items wrong")

    pinned_tree = ast.parse((ROOT / "bot" / "board_test.py").read_text(encoding="utf-8"))
    pinned = None
    for node in pinned_tree.body:
        if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == "MOD_SHEET2_CPP" for t in node.targets):
            pinned = ast.literal_eval(node.value)
    if pinned != v2_text:
        raise SystemExit("FAIL: board_test.py MOD_SHEET2_CPP does not match tests/sheet_json_test.cpp")

    v2 = board.sheet_of(json.loads(v2_text))
    checks = {
        "hero": "Kadala", "class": "Barbarian", "level": 70, "paragon": 812,
        "hardcore": True, "season": 34, "played_seconds": 123456, "deaths": 42,
    }
    for key, want in checks.items():
        if v2.get(key) != want:
            raise SystemExit("FAIL: the bot read v2 %s as %r, want %r" % (key, v2.get(key), want))
    if v2.get("skills", {}).get("active", [{}])[0] != {"name": "Bash", "rune": "Punish"}:
        raise SystemExit("FAIL: the bot read the v2 skills wrong")
    if v2["items"][1] != {"slot": "Right Hand", "name": "The Furnace",
                          "quality": 9, "ancient": True, "primal": True}:
        raise SystemExit("FAIL: the bot read the v2 items wrong")
    if "party" in v2:
        raise SystemExit("FAIL: the bot kept the v2 party names")

    future_body = json.loads(v2_text)
    future_body["v"] = 2027
    future_body["future_field"] = {"ignored": True}
    future = board.sheet_of(future_body)
    if future != v2:
        raise SystemExit("FAIL: a newer sheet version is not read as the v2 layout")

    print("bot contract test: ok, mod sheet JSON (minimal and full v2) accepted, newer versions read as v2")


if __name__ == "__main__":
    main()
