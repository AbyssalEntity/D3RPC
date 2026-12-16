#!/usr/bin/env python3
"""Tests for tools/sync.py: comment handling, edits, conflicts and symbol checks."""
import importlib.util
import io
import pathlib
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

ROOT = pathlib.Path(__file__).resolve().parent.parent
SYNC_PY = ROOT / "tools" / "sync.py"
spec = importlib.util.spec_from_file_location("d3rpc_sync", SYNC_PY)
sync = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sync)


def write(root, rel, text):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


class StripTests(unittest.TestCase):
    def test_cpp_comments_and_strings_do_not_count(self):
        text = (
            "// PlayerGetHeroName in a line comment\n"
            "/* d3_presence in a block comment */\n"
            "const char * a = \"PlayerGetHeroName\";\n"
            "const char b = 'x';\n"
            "void real_symbol();\n"
        )
        code = sync.strip_cpp(text)
        self.assertNotIn("PlayerGetHeroName", code)
        self.assertNotIn("d3_presence", code)
        self.assertTrue(sync.has_token(code, "real_symbol"))
        self.assertEqual(text.count("\n"), code.count("\n"))
        self.assertEqual(len(text), len(code))

    def test_cmake_comments_do_not_count(self):
        text = '# src/host/discord.cpp in a comment\nset(X "a#b" src/host/zar.cpp)\n'
        code = sync.strip_cmake(text)
        self.assertNotIn("src/host/discord.cpp", code)
        self.assertIn("src/host/zar.cpp", code)
        self.assertIn('"a#b"', code)


class EditTests(unittest.TestCase):
    def test_edit_cmake_comment_only_is_not_already(self):
        text = "# old line: src/host/discord.cpp\nset(PLATFORM src/host/zar.cpp)\n"
        out, state = sync.edit_cmake(text)
        self.assertEqual(state, "edited")
        self.assertIn("src/host/zar.cpp src/host/discord.cpp", out)
        self.assertIn("# old line: src/host/discord.cpp", out)

    def test_edit_cmake_already_and_missing_anchor(self):
        out, state = sync.edit_cmake("set(PLATFORM src/host/zar.cpp src/host/discord.cpp)\n")
        self.assertEqual(state, "already")
        self.assertTrue(state == "already")
        _, state = sync.edit_cmake("set(PLATFORM src/host/other.cpp)\n")
        self.assertTrue(state.startswith("skipped"))
        _, state = sync.edit_cmake("# src/host/discord.cpp\nset(PLATFORM src/host/other.cpp)\n")
        self.assertTrue(state.startswith("skipped"))

    def test_edit_decomp_already_insert_and_missing(self):
        anchor = 'list(APPEND D3_DECOMP_SOURCES "${PROJECT_SOURCE_DIR}/src/mods/dev.cpp")'
        _, state = sync.edit_decomp(anchor + '\nlist(APPEND D3_DECOMP_SOURCES "${PROJECT_SOURCE_DIR}/src/mods/presence.cpp")\n')
        self.assertEqual(state, "already")
        out, state = sync.edit_decomp(anchor + "\n")
        self.assertEqual(state, "edited")
        self.assertIn("src/mods/presence.cpp", out)
        _, state = sync.edit_decomp("# " + anchor + "\n")
        self.assertTrue(state.startswith("skipped"))

    def test_edit_dev_comment_only_is_not_already(self):
        text = (
            "// D3ModPresenceUpdate();\n"
            "void D3ModDevToolsUpdate()\n"
            "{\n"
            "    int x = 0;\n"
            "}\n"
        )
        out, state = sync.edit_dev(text)
        self.assertEqual(state, "edited")
        self.assertIn("void D3ModPresenceUpdate();", out)
        self.assertIn("D3ModPresenceUpdate();", out)
        _, state = sync.edit_dev(out)
        self.assertEqual(state, "already")
        _, state = sync.edit_dev("// D3ModPresenceUpdate();\nvoid Other()\n{\n}\n")
        self.assertTrue(state.startswith("skipped"))


class ConflictTests(unittest.TestCase):
    def test_overwritten_files_allowed_and_dev_call_allowed(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = pathlib.Path(tmp)
            write(tree, "src/host/discord.cpp", "void d3_presence(const X *);\n")
            write(tree, "src/mods/presence.cpp", "void p(){ d3_presence(&t); }\n")
            write(tree, "src/mods/dev.cpp", "void D3ModDevToolsUpdate(){ D3ModPresenceUpdate(); }\n")
            problems = sync.check_conflicts(tree)
            self.assertEqual(problems, [])

    def test_new_caller_of_old_api_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = pathlib.Path(tmp)
            write(tree, "src/mods/extra.cpp",
                  "extern \"C\" void d3_presence(const char *, const char *, int, int);\n"
                  "void f(){ d3_presence(\"a\", \"b\", 0, 0); }\n")
            problems = sync.check_conflicts(tree)
            self.assertTrue(any("src/mods/extra.cpp" in p and "d3_presence" in p for p in problems), problems)

    def test_comment_only_caller_and_header_include(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = pathlib.Path(tmp)
            write(tree, "src/mods/comment.cpp", "// d3_presence(&t);\nconst char * s = \"d3_presence\";\n")
            self.assertEqual(sync.check_conflicts(tree), [])
            write(tree, "src/mods/include.cpp", '#include "../host/presence_activity.h"\n')
            problems = sync.check_conflicts(tree)
            self.assertTrue(any("presence_activity.h" in p for p in problems), problems)

    def test_upstream_header_collision_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = pathlib.Path(tmp)
            write(tree, "src/host/sheet_json.h", "#pragma once\n")
            problems = sync.check_conflicts(tree)
            self.assertTrue(any("src/host/sheet_json.h" in p for p in problems), problems)


class SymbolTests(unittest.TestCase):
    def test_symbol_only_in_decomp_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            tree = root / "upstream"
            decomp = root / "decomp"
            target = "PlayerGetHeroName"
            present = [s for s in sync.SYMBOLS if s != target]
            write(tree, "src/x.cpp", "\n".join(present) + "\n")
            write(decomp, "src/X/Common/Player.h", "CRefString " + target + "(const Player &);\n")
            self.assertEqual(sync.check_symbols(tree, decomp), [])

    def test_symbol_missing_from_both_fails_with_decomp(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            tree = root / "upstream"
            decomp = root / "decomp"
            target = "PlayerGetHeroName"
            present = [s for s in sync.SYMBOLS if s != target]
            write(tree, "src/x.cpp", "\n".join(present) + "\n")
            write(decomp, "src/X/Common/Player.h", "// " + target + "\nconst char * s = \"" + target + "\";\n")
            self.assertEqual(sync.check_symbols(tree, decomp), [target])

    def test_missing_without_decomp_reports_unchecked(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = pathlib.Path(tmp) / "upstream"
            write(tree, "src/x.cpp", "\n".join(sync.SYMBOLS[1:]) + "\n")
            buf = io.StringIO()
            with redirect_stdout(buf):
                missing = sync.check_symbols(tree)
            self.assertEqual(missing, [])
            self.assertIn("not checked", buf.getvalue())
            self.assertIn(sync.SYMBOLS[0], buf.getvalue())

    def test_decomp_without_src_x_is_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            tree = root / "upstream"
            decomp = root / "decomp"
            write(tree, "src/x.cpp", "\n".join(sync.SYMBOLS[1:]) + "\n")
            decomp.mkdir()
            buf = io.StringIO()
            with redirect_stdout(buf):
                missing = sync.check_symbols(tree, decomp)
            self.assertIsNone(missing)
            self.assertIn("no src/X", buf.getvalue())


class SyncCommandTests(unittest.TestCase):
    def make_fixture(self, tree):
        write(tree, "CMakeLists.txt", "set(PLATFORM src/host/zar.cpp src/host/discord.cpp)\n")
        write(tree, "cmake/DecompSources.cmake",
              'list(APPEND D3_DECOMP_SOURCES "${PROJECT_SOURCE_DIR}/src/mods/presence.cpp")\n')
        write(tree, "src/mods/dev.cpp",
              "void D3ModDevToolsUpdate()\n{\n    D3ModPresenceUpdate();\n}\n")
        write(tree, "src/compat/d3_mod_settings.h",
              "#pragma once\nint IsOn(const char *s) { return d3_mod_text_on(s); }\n")
        write(tree, "src/host/mod_settings.cpp",
              "// d3_mod_text_on(s); ReplaceSettingsFile\n"
              "// kv.first == \"sheet_key\" (hidden) (hidden) (hidden)\n")

    def run_sync(self, *args):
        return subprocess.run(
            [sys.executable, str(SYNC_PY), *args],
            cwd=str(ROOT), capture_output=True, text=True)

    def test_check_exit_3_and_stale_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            tree = root / "tree"
            out = root / "drop"
            self.make_fixture(tree)
            r = self.run_sync("--tree", str(tree), "--out", str(out), "--check")
            self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
            r = self.run_sync("--tree", str(tree), "--out", str(out))
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertTrue((out / "src/host/discord.cpp").is_file())
            r = self.run_sync("--tree", str(tree), "--out", str(out), "--check")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            stale = out / "src/old.cpp"
            stale.write_text("stale\n", encoding="utf-8")
            r = self.run_sync("--tree", str(tree), "--out", str(out))
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertFalse(stale.exists())


if __name__ == "__main__":
    unittest.main()
