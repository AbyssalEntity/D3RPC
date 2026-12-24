#!/usr/bin/env python3
"""Offline tests for tools/overlay.py and the release PATCHES.json."""
import contextlib
import importlib.util
import io
import json
import os
import pathlib
import shutil
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
OVERLAY_PY = ROOT / "tools" / "overlay.py"
TMP_ROOT = pathlib.Path("/mnt/storage/tmp/buffy")
if TMP_ROOT.is_dir():
    tempfile.tempdir = str(TMP_ROOT)

spec = importlib.util.spec_from_file_location("d3rpc_overlay", OVERLAY_PY)
overlay = importlib.util.module_from_spec(spec)
spec.loader.exec_module(overlay)


def sha(data):
    return overlay.sha256(data)


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(data, str):
        data = data.encode()
    path.write_bytes(data)


def run_apply(drop, recomp, data, dry_run=False):
    argv = ["apply", "--recomp", str(recomp), "--data", str(data),
            "--manifest", str(drop / "PATCHES.json"), "--drop", str(drop)]
    if dry_run:
        argv.append("--dry-run")
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = overlay.main(argv)
    return code, out.getvalue() + err.getvalue()


def run_uninstall(recomp, data, dry_run=False):
    argv = ["uninstall", "--recomp", str(recomp), "--data", str(data)]
    if dry_run:
        argv.append("--dry-run")
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = overlay.main(argv)
    return code, out.getvalue() + err.getvalue()


class Fixture:
    def __init__(self, root):
        self.root = pathlib.Path(root)
        self.drop = self.root / "drop"
        self.recomp = self.root / "recomp"
        self.data = self.root / "data"
        write(self.recomp / "src/recomp/shared.txt",
              "header\n// local\nANCHOR_LINE\nafter\ntail\n")
        write(self.data / "saves/mods.txt", "# custom\nx = keep\n")
        write(self.data / "saves/character.dat", "save-bytes")

    def make_drop(self, *, add_text="new file\n", release="1.0.0-1",
                  block_text="    inserted line\n", anchor_target="ANCHOR_LINE",
                  context_before=None, context_after=None,
                  setting=("new_setting", "1"), anchor_id="here"):
        if context_before is None:
            context_before = ["// local"]
        if context_after is None:
            context_after = ["after"]
        files = self.drop / "files"
        blocks = self.drop / "blocks"
        files.mkdir(parents=True, exist_ok=True)
        blocks.mkdir(parents=True, exist_ok=True)
        add_bytes = add_text.encode()
        write(files / "added.txt", add_bytes)
        block = ("// D3RPC-BEGIN:demo\n" + block_text + "// D3RPC-END:demo\n")
        write(blocks / "demo.txt", block)
        manifest = {
            "format": 1,
            "release": release,
            "add": [{
                "path": "src/recomp/added.txt",
                "source": "files/added.txt",
                "sha256": sha(add_bytes),
            }],
            "block": [{
                "id": "demo",
                "path": "src/recomp/shared.txt",
                "begin": "// D3RPC-BEGIN:demo",
                "end": "// D3RPC-END:demo",
                "source": "blocks/demo.txt",
                "sha256": sha(block.encode()),
                "anchor": anchor_id,
            }],
            "anchor": [{
                "id": anchor_id,
                "path": "src/recomp/shared.txt",
                "target": anchor_target,
                "placement": "after",
                "context_before": context_before,
                "context_after": context_after,
            }],
            "setting": ([{"key": setting[0], "value": setting[1], "file": "saves/mods.txt"}]
                        if setting else []),
        }
        write(self.drop / "PATCHES.json", json.dumps(manifest))
        return manifest

    def write_manifest(self, data):
        write(self.drop / "PATCHES.json", json.dumps(data))


class ApplyTests(unittest.TestCase):
    def test_apply_dry_run_repair_and_uninstall(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Fixture(tmp)
            f.make_drop()
            original_shared = (f.recomp / "src/recomp/shared.txt").read_bytes()
            original_mods = (f.data / "saves/mods.txt").read_bytes()
            original_save = (f.data / "saves/character.dat").read_bytes()

            code, out = run_apply(f.drop, f.recomp, f.data, dry_run=True)
            self.assertEqual(code, 0, out)
            self.assertIn("would", out)
            self.assertFalse((f.recomp / "src/recomp/added.txt").exists())
            self.assertFalse((f.data / "d3rpc-installer/state.json").exists())

            code, out = run_apply(f.drop, f.recomp, f.data)
            self.assertEqual(code, 0, out)
            shared = (f.recomp / "src/recomp/shared.txt").read_text()
            self.assertIn("ANCHOR_LINE\n// D3RPC-BEGIN:demo\n", shared)
            self.assertIn("    inserted line\n", shared)
            self.assertIn("// local", shared)
            self.assertEqual((f.recomp / "src/recomp/added.txt").read_text(), "new file\n")
            mods = (f.data / "saves/mods.txt").read_text()
            self.assertIn("x = keep", mods)
            self.assertEqual(mods.count("new_setting = "), 1)
            self.assertIn("new_setting = 1", mods)
            state = json.loads((f.data / "d3rpc-installer/state.json").read_text())
            self.assertEqual(state["format"], 1)
            self.assertEqual(state["release"], "1.0.0-1")
            self.assertIn("src/recomp/added.txt", state["added"])
            self.assertIn("demo", state["blocks"])
            self.assertEqual(state["settings"][0]["key"], "new_setting")
            self.assertEqual((f.data / "d3rpc-installer/backup/src/recomp/shared.txt").read_bytes(),
                             original_shared)

            code, out = run_apply(f.drop, f.recomp, f.data)
            self.assertEqual(code, 0, out)
            self.assertIn("Already up to date", out)

            (f.recomp / "src/recomp/added.txt").unlink()
            code, out = run_apply(f.drop, f.recomp, f.data)
            self.assertEqual(code, 0, out)
            self.assertEqual((f.recomp / "src/recomp/added.txt").read_text(), "new file\n")

            code, out = run_uninstall(f.recomp, f.data)
            self.assertEqual(code, 0, out)
            self.assertEqual((f.recomp / "src/recomp/shared.txt").read_bytes(), original_shared)
            self.assertFalse((f.recomp / "src/recomp/added.txt").exists())
            self.assertEqual((f.data / "saves/mods.txt").read_bytes(), original_mods)
            self.assertEqual((f.data / "saves/character.dat").read_bytes(), original_save)
            self.assertFalse((f.data / "d3rpc-installer/state.json").exists())
            self.assertFalse((f.data / "d3rpc-installer").exists())

    def test_apply_creates_saves_folder_when_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Fixture(tmp)
            shutil.rmtree(f.data / "saves")
            write(f.data / "build/d3", "")
            f.make_drop()
            code, out = run_apply(f.drop, f.recomp, f.data, dry_run=True)
            self.assertEqual(code, 0, out)
            self.assertFalse((f.data / "saves").exists())
            code, out = run_apply(f.drop, f.recomp, f.data)
            self.assertEqual(code, 0, out)
            self.assertTrue((f.data / "saves/mods.txt").is_file())
            mods = (f.data / "saves/mods.txt").read_text()
            self.assertIn("new_setting = 1", mods)
            shutil.rmtree(f.data / "saves")
            code, out = run_uninstall(f.recomp, f.data)
            self.assertEqual(code, 0, out)
            self.assertFalse((f.data / "saves").exists())

    def test_invalid_data_folder_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Fixture(tmp)
            shutil.rmtree(f.data / "saves")
            f.make_drop()
            code, out = run_apply(f.drop, f.recomp, f.data)
            self.assertEqual(code, 1)
            self.assertIn("not a game data folder", out)
            self.assertFalse((f.recomp / "src/recomp/added.txt").exists())

    def test_existing_setting_is_kept_and_not_duplicated(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Fixture(tmp)
            write(f.data / "saves/mods.txt", "new_setting = 9\nx = keep\n")
            f.make_drop(setting=("new_setting", "1"))
            code, out = run_apply(f.drop, f.recomp, f.data)
            self.assertEqual(code, 0, out)
            mods = (f.data / "saves/mods.txt").read_text()
            self.assertEqual(mods.count("new_setting ="), 1)
            self.assertIn("new_setting = 9", mods)
            code, out = run_uninstall(f.recomp, f.data)
            self.assertEqual(code, 0, out)
            self.assertEqual((f.data / "saves/mods.txt").read_text(), "new_setting = 9\nx = keep\n")

    def test_update_block_and_add_from_recorded_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Fixture(tmp)
            f.make_drop(release="1.0.0-1", add_text="v1\n", block_text="    one\n")
            code, out = run_apply(f.drop, f.recomp, f.data)
            self.assertEqual(code, 0, out)
            original = "header\n// local\nANCHOR_LINE\nafter\ntail\n"

            shutil.rmtree(f.drop / "files")
            shutil.rmtree(f.drop / "blocks")
            f.make_drop(release="1.0.0-2", add_text="v2\n", block_text="    two\n")
            code, out = run_apply(f.drop, f.recomp, f.data)
            self.assertEqual(code, 0, out)
            self.assertEqual((f.recomp / "src/recomp/added.txt").read_text(), "v2\n")
            shared = (f.recomp / "src/recomp/shared.txt").read_text()
            self.assertIn("    two\n", shared)
            self.assertNotIn("    one\n", shared)
            self.assertEqual(json.loads((f.data / "d3rpc-installer/state.json").read_text())["release"], "1.0.0-2")
            code, out = run_uninstall(f.recomp, f.data)
            self.assertEqual(code, 0, out)
            self.assertEqual((f.recomp / "src/recomp/shared.txt").read_text(), original)

    def test_user_edited_block_and_added_file_conflict_and_uninstall_keeps(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Fixture(tmp)
            f.make_drop()
            self.assertEqual(run_apply(f.drop, f.recomp, f.data)[0], 0)
            shared = f.recomp / "src/recomp/shared.txt"
            edited = shared.read_text().replace("    inserted line", "    my edit")
            shared.write_text(edited)
            code, out = run_apply(f.drop, f.recomp, f.data)
            self.assertEqual(code, 1)
            self.assertIn("CONFLICT", out)
            self.assertIn("demo", out)
            self.assertEqual(shared.read_text(), edited)

            added = f.recomp / "src/recomp/added.txt"
            added.write_text("my added edit\n")
            shared.write_text((f.data / "d3rpc-installer/backup/src/recomp/shared.txt").read_text())
            code, out = run_apply(f.drop, f.recomp, f.data)
            self.assertEqual(code, 1)
            self.assertIn("CONFLICT", out)
            self.assertIn("added.txt", out)
            self.assertEqual(added.read_text(), "my added edit\n")

            shared.write_text(edited)
            code, out = run_uninstall(f.recomp, f.data)
            self.assertEqual(code, 0, out)
            self.assertIn("SKIP", out)
            self.assertIn("demo", out)
            self.assertIn("my edit", shared.read_text())
            self.assertIn("my added edit", added.read_text())

    def test_changed_anchor_and_bad_manifest_stop_before_any_write(self):
        cases = [
            ("missing target", dict(anchor_target="NOPE")),
            ("changed context", dict(context_before=["// other"])),
            ("missing context", dict(context_after=["nope"])),
            ("duplicate target", dict(anchor_target="ANCHOR_LINE")),
            ("unused anchor", dict(anchor_id="other")),
        ]
        for name, kwargs in cases:
            with self.subTest(name):
                with tempfile.TemporaryDirectory() as tmp:
                    f = Fixture(tmp)
                    if name == "duplicate target":
                        write(f.recomp / "src/recomp/shared.txt",
                              "ANCHOR_LINE\nANCHOR_LINE\n")
                    if name == "unused anchor":
                        f.make_drop()
                        manifest = json.loads((f.drop / "PATCHES.json").read_text())
                        manifest["anchor"].append({"id": "unused", "path": "src/recomp/shared.txt",
                                                   "target": "header", "placement": "after"})
                        manifest["block"][0]["anchor"] = "here"
                        f.write_manifest(manifest)
                    else:
                        f.make_drop(**kwargs)
                    before = {str(p): p.read_bytes() for p in f.root.rglob("*") if p.is_file()}
                    code, out = run_apply(f.drop, f.recomp, f.data)
                    self.assertEqual(code, 1, name + ": " + out)
                    self.assertTrue("conflict" in out.lower() or "error" in out.lower(), out)
                    if name != "unused anchor":
                        self.assertIn("demo", out)
                    after = {str(p): p.read_bytes() for p in f.root.rglob("*") if p.is_file()}
                    self.assertEqual(before, after, name)

    def test_manifest_validation(self):
        def bad(change, msg):
            with tempfile.TemporaryDirectory() as tmp:
                f = Fixture(tmp)
                f.make_drop()
                manifest = json.loads((f.drop / "PATCHES.json").read_text())
                change(f, manifest)
                f.write_manifest(manifest)
                code, out = run_apply(f.drop, f.recomp, f.data)
                self.assertEqual(code, 1, msg + ": " + out)
                self.assertIn(msg, out)
                self.assertFalse((f.recomp / "src/recomp/added.txt").exists())
                self.assertFalse((f.data / "d3rpc-installer/state.json").exists())

        with tempfile.TemporaryDirectory() as tmp:
            f = Fixture(tmp)
            f.make_drop()
            (f.drop / "PATCHES.json").write_text("{bad json\n")
            code, out = run_apply(f.drop, f.recomp, f.data)
            self.assertEqual(code, 1)
            self.assertIn("bad JSON", out)

        bad(lambda f, m: m["add"][0].__setitem__("sha256", "0" * 64), "sha256")
        bad(lambda f, m: m["add"][0].__setitem__("path", "/tmp/evil"), "relative")
        bad(lambda f, m: m["add"][0].__setitem__("path", "src/../evil"), "safe relative")
        bad(lambda f, m: m["add"].append(dict(m["add"][0])), "duplicate add")
        bad(lambda f, m: m["block"].append(dict(m["block"][0])), "duplicate block")
        bad(lambda f, m: m["anchor"].append(dict(m["anchor"][0])), "duplicate anchor")
        bad(lambda f, m: m["block"][0].__setitem__("source", "blocks/nope.txt"), "missing")
        bad(lambda f, m: m["block"][0].__setitem__("anchor", "nope"), "unknown anchor")
        bad(lambda f, m: m["block"][0].__setitem__("sha256", "0" * 64), "sha256")
        bad(lambda f, m: m.__setitem__("parts", {"add-only": [], "glue": []}), "parts.add-only")
        bad(lambda f, m: m.__setitem__("parts", None), "parts must be an object")
        bad(lambda f, m: m.__setitem__("parts", {
            "add-only": [m["add"][0]["path"]], "glue": ["demo"], "other": []
        }), "unknown key")

    def test_markers_broken_or_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Fixture(tmp)
            f.make_drop()
            shared = f.recomp / "src/recomp/shared.txt"
            original = shared.read_text()
            shared.write_text(original + "// D3RPC-BEGIN:demo\n")
            code, out = run_apply(f.drop, f.recomp, f.data)
            self.assertEqual(code, 1)
            self.assertIn("CONFLICT", out)
            self.assertEqual(shared.read_text(), original + "// D3RPC-BEGIN:demo\n")

        with tempfile.TemporaryDirectory() as tmp:
            f = Fixture(tmp)
            f.make_drop()
            manifest = json.loads((f.drop / "PATCHES.json").read_text())
            del manifest["block"][0]["anchor"]
            manifest["anchor"] = []
            f.write_manifest(manifest)
            code, out = run_apply(f.drop, f.recomp, f.data)
            self.assertEqual(code, 1)
            self.assertIn("CONFLICT", out)
            self.assertIn("no anchor", out)
            self.assertFalse((f.recomp / "src/recomp/added.txt").exists())

    def test_invalid_state_refuses_to_guess(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Fixture(tmp)
            f.make_drop()
            state = f.data / "d3rpc-installer/state.json"
            write(state, json.dumps({"format": 99, "release": "x"}))
            code, out = run_apply(f.drop, f.recomp, f.data)
            self.assertEqual(code, 1)
            self.assertIn("CONFLICT", out)
            self.assertIn("state", out)
            self.assertFalse((f.recomp / "src/recomp/added.txt").exists())

    def test_recomp_mismatch_is_a_conflict(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Fixture(tmp)
            f.make_drop()
            self.assertEqual(run_apply(f.drop, f.recomp, f.data)[0], 0)
            other = f.root / "other"
            shutil.copytree(f.recomp, other)
            code, out = run_apply(f.drop, other, f.data)
            self.assertEqual(code, 1)
            self.assertIn("CONFLICT", out)
            self.assertIn("same --recomp", out)
            code, out = run_uninstall(other, f.data)
            self.assertEqual(code, 1)
            self.assertIn("belongs to", out)

    def test_preexisting_identical_add_file_is_not_removed(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Fixture(tmp)
            f.make_drop()
            write(f.recomp / "src/recomp/added.txt", "new file\n")
            code, out = run_apply(f.drop, f.recomp, f.data)
            self.assertEqual(code, 0, out)
            state = json.loads((f.data / "d3rpc-installer/state.json").read_text())
            self.assertNotIn("src/recomp/added.txt", state["added"])
            code, out = run_uninstall(f.recomp, f.data)
            self.assertEqual(code, 0, out)
            self.assertEqual((f.recomp / "src/recomp/added.txt").read_text(), "new file\n")

    def test_cli_help_and_dry_run(self):
        import subprocess
        r = subprocess.run([sys.executable, str(OVERLAY_PY), "--help"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0)
        self.assertIn("add-only", r.stdout)


class SharedAnchorHelperTests(unittest.TestCase):
    def manifest(self, placement="after"):
        block = {
            "id": "demo",
            "path": "src/recomp/shared.txt",
            "lines": ["// D3RPC-BEGIN:demo", "    inserted line", "// D3RPC-END:demo"],
            "anchor": "here",
        }
        anchor = {
            "id": "here",
            "path": "src/recomp/shared.txt",
            "target": ["ANCHOR_LINE"],
            "placement": placement,
            "context_before": ["// local"],
            "context_after": ["after"],
        }
        return {"block": {"demo": block}, "anchor": {"here": anchor}}

    def test_text_helper_inserts_after_and_before(self):
        text = "header\n// local\nANCHOR_LINE\nafter\ntail\n"
        after = overlay.apply_anchor_block_text(self.manifest("after"), "demo", text)
        self.assertIn("ANCHOR_LINE\n// D3RPC-BEGIN:demo\n    inserted line\n// D3RPC-END:demo\nafter\n", after)
        before = overlay.apply_anchor_block_text(self.manifest("before"), "demo", text)
        self.assertIn("// local\n// D3RPC-BEGIN:demo\n    inserted line\n// D3RPC-END:demo\nANCHOR_LINE\nafter\n", before)

    def test_text_helper_keeps_newlines_and_final_newline(self):
        manifest = self.manifest()
        crlf = "header\r\n// local\r\nANCHOR_LINE\r\nafter\r\ntail\r\n"
        patched = overlay.apply_anchor_block_text(manifest, "demo", crlf)
        self.assertIn("ANCHOR_LINE\r\n// D3RPC-BEGIN:demo\r\n", patched)
        self.assertTrue(patched.endswith("tail\r\n"))
        no_final = "header\n// local\nANCHOR_LINE\nafter\ntail"
        patched = overlay.apply_anchor_block_text(manifest, "demo", no_final)
        self.assertIn("ANCHOR_LINE\n// D3RPC-BEGIN:demo\n", patched)
        self.assertFalse(patched.endswith("\n"))
        at_eof = self.manifest()
        at_eof["anchor"]["here"]["context_after"] = []
        patched = overlay.apply_anchor_block_text(at_eof, "demo", "header\n// local\nANCHOR_LINE")
        self.assertTrue(patched.endswith("// D3RPC-END:demo\n"))

    def test_text_helper_rejects_bad_anchor(self):
        manifest = self.manifest()
        with self.assertRaises(overlay.Conflict):
            overlay.apply_anchor_block_text(manifest, "demo", "header\nANCHOR_LINE\nafter\n")
        manifest["anchor"]["here"]["path"] = "src/recomp/other.txt"
        with self.assertRaises(overlay.Conflict):
            overlay.apply_anchor_block_text(manifest, "demo",
                                            "header\n// local\nANCHOR_LINE\nafter\ntail\n")


class RecompLauncherTests(unittest.TestCase):
    def test_shared_mods_file_and_build_dirs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            standalone = root / "standalone"
            write(standalone / "build/d3", "")
            write(standalone / "build-server/CMakeCache.txt", "")
            solo = root / "solo/ps4"
            write(solo / "saves/mods.txt", "")
            self.assertEqual(overlay.d3_data.mods_file(standalone),
                             str(standalone / "saves/mods.txt"))
            self.assertEqual(overlay.d3_data.build_folders(standalone),
                             [str(standalone / "build"), str(standalone / "build-server")])
            self.assertEqual(overlay.d3_data.mods_file(solo),
                             str(solo / "saves/mods.txt"))

            launcher = root / "game/recompdata"
            ps4 = launcher / "ps4"
            switch = launcher / "switch"
            write(ps4 / "build/CMakeCache.txt", "")
            write(ps4 / "build-server/CMakeCache.txt", "")
            self.assertEqual(overlay.d3_data.mods_file(ps4),
                             str(ps4 / "saves/mods.txt"))
            write(switch / "build/d3", "")
            write(switch / "build-server/d3", "")
            self.assertEqual(overlay.d3_data.mods_file(ps4), str(launcher / "mods.txt"))
            self.assertEqual(overlay.d3_data.build_folders(ps4),
                             [str(ps4 / "build"), str(switch / "build"),
                              str(ps4 / "build-server"), str(switch / "build-server")])
            write(launcher / "mods.txt", "discord = 1\n")
            self.assertEqual(overlay.d3_data.mods_file(ps4), str(launcher / "mods.txt"))
            (launcher / "mods.txt").unlink()
            (switch / "build/d3").unlink()
            with mock.patch.dict(os.environ, {"RECOMPLAUNCHER_DATA": str(launcher)}):
                self.assertEqual(overlay.d3_data.mods_file(ps4), str(launcher / "mods.txt"))

    def test_shared_mods_file_apply_and_uninstall(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Fixture(tmp)
            launcher = f.root / "recompdata"
            data = launcher / "ps4"
            write(data / "build/CMakeCache.txt", "x\n")
            write(launcher / "games.txt", "ps4\n")
            original_mods = b"# RecompLauncher settings\r\ndiscord = 1\r\nrender_size = 1920x1080\r\n"
            write(launcher / "mods.txt", original_mods)
            f.make_drop(setting=("discord_app", "962491557716566056"))
            original_shared = (f.recomp / "src/recomp/shared.txt").read_bytes()

            code, out = run_apply(f.drop, f.recomp, data, dry_run=True)
            self.assertEqual(code, 0, out)
            self.assertEqual((launcher / "mods.txt").read_bytes(), original_mods)
            self.assertFalse((data / "d3rpc-installer").exists())

            code, out = run_apply(f.drop, f.recomp, data)
            self.assertEqual(code, 0, out)
            mods = (launcher / "mods.txt").read_bytes()
            self.assertIn(b"# RecompLauncher settings\r\n", mods)
            self.assertIn(b"render_size = 1920x1080\r\n", mods)
            self.assertIn(b"discord_app = 962491557716566056\r\n", mods)
            self.assertFalse((data / "saves/mods.txt").exists())
            state = json.loads((data / "d3rpc-installer/state.json").read_text())
            self.assertEqual(state["settings"][0]["file"], "saves/mods.txt")
            self.assertEqual((data / "d3rpc-installer/backup/external/mods.txt").read_bytes(),
                             original_mods)

            code, out = run_apply(f.drop, f.recomp, data)
            self.assertEqual(code, 0, out)
            self.assertIn("Already up to date", out)
            code, out = run_uninstall(f.recomp, data)
            self.assertEqual(code, 0, out)
            self.assertEqual((launcher / "mods.txt").read_bytes(), original_mods)
            self.assertEqual((f.recomp / "src/recomp/shared.txt").read_bytes(), original_shared)
            self.assertFalse((data / "d3rpc-installer").exists())

    def test_migrates_old_local_settings_to_shared_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Fixture(tmp)
            launcher = f.root / "recompdata"
            data = launcher / "ps4"
            write(data / "build/CMakeCache.txt", "x\n")
            write(data / "saves/mods.txt", "# old local\ndiscord = 1\nkeep = yes\n")
            f.make_drop(setting=("discord_app", "962491557716566056"))
            code, out = run_apply(f.drop, f.recomp, data)
            self.assertEqual(code, 0, out)
            self.assertIn("discord_app = 962491557716566056",
                          (data / "saves/mods.txt").read_text())

            shared_text = "# launcher\nrender_size = 1920x1080\ndiscord = 1\n"
            write(launcher / "games.txt", "ps4\n")
            write(launcher / "mods.txt", shared_text)
            code, out = run_apply(f.drop, f.recomp, data)
            self.assertEqual(code, 0, out)
            shared = (launcher / "mods.txt").read_text()
            self.assertIn("render_size = 1920x1080", shared)
            self.assertIn("discord_app = 962491557716566056", shared)
            local = (data / "saves/mods.txt").read_text()
            self.assertIn("# old local", local)
            self.assertIn("discord = 1", local)
            self.assertIn("keep = yes", local)
            self.assertNotIn("discord_app", local)

            code, out = run_uninstall(f.recomp, data)
            self.assertEqual(code, 0, out)
            self.assertEqual((launcher / "mods.txt").read_text(), shared_text)
            self.assertEqual((data / "saves/mods.txt").read_text(),
                             "# old local\ndiscord = 1\nkeep = yes\n")


class ReleaseManifestTests(unittest.TestCase):
    def test_release_block_keeps_every_added_file_out_of_old_files(self):
        m = overlay.load_manifest(ROOT / "PATCHES.json", ROOT)
        block = m["block"].get("release-keep-d3rpc")
        self.assertIsNotNone(block)
        self.assertEqual(block["path"], "src/recomp/tools/release.py")
        text = (ROOT / block["source"]).read_text(encoding="utf-8")
        kept = set()
        for line in text.splitlines():
            line = line.strip()
            if line.startswith('"recomp/') and line.endswith('",'):
                kept.add("src/recomp/" + line[1:-2][len("recomp/"):])
        self.assertEqual(kept, set(m["parts"]["add-only"]))

        anchor = m["anchor"][block["anchor"]]
        target = anchor["target"] if isinstance(anchor["target"], list) else [anchor["target"]]
        source = "\n".join(
            ["import pathlib", "", "def clear_leftovers(src=None):"] +
            anchor["context_before"] + target + anchor["context_after"] +
            ["        return", "    return listed"]) + "\n"
        patched = overlay.apply_anchor_block_text(m, "release-keep-d3rpc", source)
        namespace = {}
        exec(compile(patched, "release.py", "exec"), namespace)
        with tempfile.TemporaryDirectory() as tmp:
            src = pathlib.Path(tmp) / "src"
            write(src / "files.txt", "decomp/CMakeLists.txt\nrecomp/CMakeLists.txt\n")
            listed = namespace["clear_leftovers"](src)
        self.assertEqual(listed[:2], ["decomp/CMakeLists.txt", "recomp/CMakeLists.txt"])
        self.assertEqual(set(listed[2:]), {"recomp/" + rel[len("src/recomp/"):] for rel in kept})

    def test_repo_manifest_loads_and_applies_directly(self):
        m = overlay.load_manifest(ROOT / "PATCHES.json", ROOT)
        self.assertEqual(m["release"], (ROOT / "VERSION").read_text().strip())
        self.assertGreaterEqual(len(m["add"]), 4)
        self.assertGreaterEqual(len(m["block"]), 8)
        self.assertEqual(m["parts"]["add-only"], sorted(m["add"]))
        self.assertEqual(m["parts"]["glue"], sorted(m["block"]))
        self.assertIn("src/recomp/src/host/d3rpc_settings.h", m["parts"]["add-only"])
        self.assertNotIn("settings-helper", m["parts"]["glue"])
        for item in m["add"].values():
            self.assertTrue(item["source"].startswith("src/recomp/"), item["source"])
        for item in m["block"].values():
            self.assertTrue(item["source"].startswith("blocks/"), item["source"])

        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            # Build a synthetic upstream source tree that holds every anchor once.
            recomp = root / "recomp"
            data = root / "data"
            by_path = {}
            for anchor in m["anchor"].values():
                by_path.setdefault(anchor["path"], []).extend(
                    anchor["context_before"] + anchor["target"] + anchor["context_after"])
                by_path[anchor["path"]].append("// fixture separator")
            for rel, lines in by_path.items():
                write(recomp / rel, "\n".join(lines) + "\n")
            write(data / "saves/mods.txt", "# custom\ndiscord = 0\nsheet_key = keep\n")
            snap = {str(p.relative_to(recomp)): p.read_bytes()
                    for p in recomp.rglob("*") if p.is_file()}

            code, out = run_apply(ROOT, recomp, data)
            self.assertEqual(code, 0, out)
            for item in m["add"].values():
                target = recomp / item["path"]
                if item["text"]:
                    self.assertEqual(overlay.normalize(target.read_bytes()), item["data"])
                else:
                    self.assertEqual(target.read_bytes(), item["data"])
            for bid, block in m["block"].items():
                text = (recomp / block["path"]).read_text()
                self.assertIn(block["begin"], text)
                self.assertIn(block["end"], text)
            mods = (data / "saves/mods.txt").read_text()
            self.assertIn("discord = 0", mods)
            self.assertNotIn("discord = 1", mods)
            self.assertEqual(mods.count("sheet_key = keep"), 1)
            self.assertIn("discord_app = 962491557716566056", mods)
            self.assertFalse((recomp / "shared.txt").exists())

            code, out = run_uninstall(recomp, data)
            self.assertEqual(code, 0, out)
            for rel, raw in snap.items():
                self.assertEqual((recomp / rel).read_bytes(), raw, rel)
            self.assertEqual((data / "saves/mods.txt").read_text(),
                             "# custom\ndiscord = 0\nsheet_key = keep\n")
            for item in m["add"].values():
                self.assertFalse((recomp / item["path"]).exists())


if __name__ == "__main__":
    unittest.main()
