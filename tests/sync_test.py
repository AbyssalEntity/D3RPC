#!/usr/bin/env python3
import importlib.util
import io
import json
import pathlib
import shutil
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
OVERLAY_PY = ROOT / "tools" / "overlay.py"
overlay_spec = importlib.util.spec_from_file_location("d3rpc_sync_overlay", OVERLAY_PY)
overlay = importlib.util.module_from_spec(overlay_spec)
overlay_spec.loader.exec_module(overlay)
D3RPC_PY = ROOT / "tools" / "d3rpc.py"
d3rpc_spec = importlib.util.spec_from_file_location("d3rpc_tool", D3RPC_PY)
d3rpc = importlib.util.module_from_spec(d3rpc_spec)
d3rpc_spec.loader.exec_module(d3rpc)

def write(root, rel, text):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")

class ToolFallbackTests(unittest.TestCase):
    def test_builtin_lists_match_release_manifest(self):
        manifest = json.loads((ROOT / "PATCHES.json").read_text(encoding="utf-8"))
        prefix = "src/recomp/"
        add_only = sorted(item["path"][len(prefix):] for item in manifest["add"]
                          if item["path"].startswith(prefix))
        glue = sorted((item["path"][len(prefix):], "D3RPC-BEGIN:" + item["id"])
                      for item in manifest["block"]
                      if item["path"].startswith(prefix))
        self.assertEqual(sorted(d3rpc.DROP_FILES), add_only)
        self.assertEqual(sorted(d3rpc.SHARED_BLOCKS), glue)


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

    def test_upstream_menu_collisions_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = pathlib.Path(tmp)
            write(tree, "src/mods/d3rpc_options.h", "// upstream now has this\n")
            problems = sync.check_conflicts(tree)
            self.assertTrue(any("src/mods/d3rpc_options.h" in p for p in problems), problems)
        with tempfile.TemporaryDirectory() as tmp:
            tree = pathlib.Path(tmp)
            write(tree, "src/mods/options_page.inc",
                  'D3_MOD_PAGE("Mods: D3RPC", kRows, -1, -1),\n')
            problems = sync.check_conflicts(tree)
            self.assertTrue(any("Mods: D3RPC" in p for p in problems), problems)
        with tempfile.TemporaryDirectory() as tmp:
            tree = pathlib.Path(tmp)
            write(tree, "src/mods/mod_rows.h",
                  "static const char * const kD3RpcRows[][3] = {};\n")
            problems = sync.check_conflicts(tree)
            self.assertTrue(any("kD3RpcRows" in p for p in problems), problems)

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

class EditModSettingsTests(unittest.TestCase):
    def test_accepts_the_replace_file_writer(self):
        text = (
            '#include "../compat/d3_mod_settings.h"\n'
            '#include "../compat/d3_host_malloc.h"\n'
            '#include "../compat/d3_replace_file.h"\n'
            '// d3_mod_text_on(s);\n'
            '// kv.first == "sheet_key" || kv.first == "host_key" (hidden) (hidden) (hidden)\n'
            'void WriteFile()\n{\n'
            '    if (!d3_replace_file(temp.c_str(), path.c_str())) { remove(temp.c_str()); }\n'
            '}\n'
            'void WriteAll(const Str & path, const Str & text)\n{\n'
            '    if (!d3_replace_file(temp.c_str(), path.c_str())) { remove(temp.c_str()); }\n'
            '}\n')
        edited, state = sync.edit_mod_settings(text)
        self.assertEqual(state, "edited")
        self.assertIn('#include "d3rpc_settings.h"', edited)
        self.assertIn("d3_replace_file(", edited)


class SyncCommandTests(unittest.TestCase):
    def make_fixture(self, tree):
        import sys as _sys
        _sys.path.insert(0, str(ROOT / "tools"))
        import make_manifest
        write(tree, "CMakeLists.txt", "set(PLATFORM src/host/zar.cpp src/host/discord.cpp)\n")
        write(tree, "src/mods/dev.cpp", "void D3ModDevToolsUpdate(){ D3ModPresenceUpdate(); }\n")
        by_path = {}
        for anchor in make_manifest.ANCHORS:
            rel = anchor["path"]
            rel = rel[len("src/recomp/"):] if rel.startswith("src/recomp/") else rel
            if rel == "src/host/mod_settings.cpp":
                continue
            target = anchor["target"] if isinstance(anchor["target"], list) else [anchor["target"]]
            lines = by_path.setdefault(rel, [])
            lines.extend(anchor.get("context_before", []))
            lines.extend(target)
            lines.extend(anchor.get("context_after", []))
            lines.append("")
        write(tree, "src/host/mod_settings.cpp",
              "// The mods' settings (src/compat/d3_mod_settings.h): <save>/mods.txt over the build's values.\n"
              "//\n"
              "#include \"../compat/d3_mod_settings.h\"\n"
              "// d3_mod_text_on(s); ReplaceSettingsFile\n"
              "// kv.first == \"sheet_key\" || kv.first == \"host_key\" (hidden) (hidden) (hidden)\n"
              "}\n"
              "\n"
              "extern \"C\" int d3_mods_reverted(void)\n"
              "{\n"
              "    return g_reverted.load();\n"
              "}\n")
        for rel, lines in by_path.items():
            write(tree, rel, "\n".join(lines) + "\n")
        cmake = tree / "CMakeLists.txt"
        text = cmake.read_text(encoding="utf-8") if cmake.is_file() else ""
        write(tree, "CMakeLists.txt", "set(PLATFORM src/host/zar.cpp src/host/discord.cpp)\n" + text)

    def run_sync(self, *args):
        return subprocess.run(
            [sys.executable, str(SYNC_PY), *args],
            cwd=str(ROOT), capture_output=True, text=True)

    def test_check_exit_3_and_stale_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            tree = root / "tree"
            out = root / "drop"
            blocks = root / "blocks"
            self.make_fixture(tree)
            shutil.copytree(ROOT / "blocks", blocks)
            base = ["--tree", str(tree), "--out", str(out), "--blocks", str(blocks)]
            r = self.run_sync(*(base + ["--check"]))
            self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
            r = self.run_sync(*base)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertTrue((out / "src/host/d3rpc_discord.inc").is_file())
            self.assertTrue((out / "src/mods/d3rpc_options.h").is_file())
            self.assertTrue((out / "src/mods/d3rpc_presence.inc").is_file())
            self.assertEqual(
                (out / "src/mods/d3rpc_version.h").read_text(encoding="utf-8"),
                sync.version_header_text((ROOT / "VERSION").read_text(encoding="utf-8").strip()))
            self.assertTrue((out / "src/mods/server_host.cpp").is_file())
            self.assertTrue((out / "src/nn/ldn/portmap.cpp").is_file())
            self.assertTrue((out / "src/host/d3rpc_mod_settings.inc").is_file())
            self.assertTrue((out / "src/host/d3rpc_settings.h").is_file())
            self.assertIn('#include "d3rpc_settings.h"',
                          (out / "src/host/d3rpc_mod_settings.inc").read_text(encoding="utf-8"))
            self.assertFalse((out / "src/host/discord.cpp").exists())
            self.assertFalse((out / "src/mods/options_page.inc").exists())
            self.assertTrue((root / "PATCHES.json").is_file())
            manifest = overlay.load_manifest(root / "PATCHES.json", root)
            for item in manifest["add"].values():
                self.assertTrue(item["source"].startswith("drop/"), item["source"])
            for item in manifest["block"].values():
                self.assertTrue(item["source"].startswith("blocks/"), item["source"])
            r = self.run_sync(*(base + ["--check"]))
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            stale = out / "src/old.cpp"
            stale.write_text("stale\n", encoding="utf-8")
            r = self.run_sync(*base)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertFalse(stale.exists())

if __name__ == "__main__":
    unittest.main()
