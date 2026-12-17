#!/usr/bin/env python3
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

OPTIONS_PAGE_MIN = '''const ModPage sgarModPages[] = {
    D3_MOD_PAGE("Mods: Loot Filter", kD3ModLootRows, -1, -1),
};
#undef D3_MOD_PAGE
const int32 cnModPages = (int32)(sizeof(sgarModPages) / sizeof(sgarModPages[0]));
void sAddRestart(SelectionArray & tList, int32 nPage)
{
    if ((nPage == PAGE_HUD ||
         nPage == PAGE_AUTOCAST || nPage == PAGE_LOOT) &&
        !sPageNeedsRestart(nPage)) return;
}
CRefString D3ModOptionsTooltip()
{
    if (true)
    {
        if ((int32)tSelection.m_eOptionID >= MOD_TAB && (int32)tSelection.m_eOptionID < MOD_TAB + cnModPages)
        {
            sText = "other";
            return sText;
        }
        return StringListFetch(tSelection.m_sToolTip);
    }
}
'''

class MenuEditTests(unittest.TestCase):
    def test_edit_mod_rows_adds_include_and_is_idempotent(self):
        up = "namespace D3ModRows {\n}  // namespace D3ModRows\n"
        out, state = sync.edit_mod_rows(up)
        self.assertEqual(state, "edited")
        self.assertIn('#include "d3rpc_options.h"', out)
        self.assertLess(out.index('#include "d3rpc_options.h"'), out.index("}  // namespace D3ModRows"))
        out2, state = sync.edit_mod_rows(out)
        self.assertEqual(state, "already")
        self.assertEqual(out2, out)
        _, state = sync.edit_mod_rows("// no end\n")
        self.assertTrue(state.startswith("skipped"))

    def test_edit_options_page_appends_at_end_and_is_idempotent(self):
        out, state = sync.edit_options_page(OPTIONS_PAGE_MIN)
        self.assertEqual(state, "edited")
        block = out.split("const ModPage sgarModPages[] = {", 1)[1].split("\n};", 1)[0]
        lines = [line.strip() for line in block.splitlines() if line.strip()]
        self.assertEqual(lines[-1], 'D3_MOD_PAGE("Mods: D3RPC", kD3RpcRows, -1, -1),  // PAGE_D3RPC')
        self.assertIn('D3_MOD_PAGE("Mods: Loot Filter", kD3ModLootRows, -1, -1),', out)
        self.assertIn("const int32 PAGE_D3RPC = cnModPages - 1;", out)
        self.assertIn("if (nPage == PAGE_D3RPC) return;", out)
        self.assertIn("MOD_TAB + PAGE_D3RPC", out)
        self.assertIn("Discord presence: what your friends see on your Discord profile.", out)
        out2, state = sync.edit_options_page(out)
        self.assertEqual(state, "already")
        self.assertEqual(out2, out)

    def test_edit_options_page_stays_after_new_upstream_pages(self):
        up = OPTIONS_PAGE_MIN.replace(
            '    D3_MOD_PAGE("Mods: Loot Filter", kD3ModLootRows, -1, -1),\n',
            '    D3_MOD_PAGE("Mods: Loot Filter", kD3ModLootRows, -1, -1),\n'
            '    D3_MOD_PAGE("Mods: New", kD3NewRows, -1, -1),\n')
        out, state = sync.edit_options_page(up)
        self.assertEqual(state, "edited")
        block = out.split("const ModPage sgarModPages[] = {", 1)[1].split("\n};", 1)[0]
        lines = [line.strip() for line in block.splitlines() if line.strip()]
        self.assertEqual(lines[-2], 'D3_MOD_PAGE("Mods: New", kD3NewRows, -1, -1),')
        self.assertEqual(lines[-1], 'D3_MOD_PAGE("Mods: D3RPC", kD3RpcRows, -1, -1),  // PAGE_D3RPC')

    def test_edit_options_page_missing_anchors_fails(self):
        broken = [
            OPTIONS_PAGE_MIN.replace("const ModPage sgarModPages[] = {\n", ""),
            OPTIONS_PAGE_MIN.replace("const int32 cnModPages", "const int32 xModPages"),
            OPTIONS_PAGE_MIN.replace("void sAddRestart(SelectionArray & tList, int32 nPage)\n{\n", "void sAddRestart(Other & tList)\n{\n"),
            OPTIONS_PAGE_MIN.replace(
                "        if ((int32)tSelection.m_eOptionID >= MOD_TAB && (int32)tSelection.m_eOptionID < MOD_TAB + cnModPages)\n",
                ""),
        ]
        for text in broken:
            _, state = sync.edit_options_page(text)
            self.assertTrue(state.startswith("skipped"), state)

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
              "// d3_mod_text_on(s); ReplaceSettingsFile\n"
              "// kv.first == \"sheet_key\" (hidden) (hidden) (hidden)\n"
              "}\n"
              "\n"
              "extern \"C\" int d3_mods_reverted(void)\n"
              "{\n"
              "    return g_reverted.load();\n"
              "}\n")
        for rel, lines in by_path.items():
            write(tree, rel, "\n".join(lines) + "\n")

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
            self.assertTrue((out / "src/host/d3rpc_discord.inc").is_file())
            self.assertTrue((out / "src/mods/d3rpc_options.h").is_file())
            self.assertTrue((out / "src/mods/d3rpc_presence.inc").is_file())
            self.assertTrue((out / "src/host/d3rpc_mod_settings.inc").is_file())
            self.assertFalse((out / "src/host/discord.cpp").exists())
            self.assertFalse((out / "src/mods/options_page.inc").exists())
            self.assertTrue((root / "PATCHES.json").is_file())
            r = self.run_sync("--tree", str(tree), "--out", str(out), "--check")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            stale = out / "src/old.cpp"
            stale.write_text("stale\n", encoding="utf-8")
            r = self.run_sync("--tree", str(tree), "--out", str(out))
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertFalse(stale.exists())

if __name__ == "__main__":
    unittest.main()
