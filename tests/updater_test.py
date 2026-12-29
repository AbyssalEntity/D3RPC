#!/usr/bin/env python3
import datetime
import hashlib
import importlib.util
import json
import pathlib
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("d3rpc_updater", ROOT / "tools" / "updater.py")
updater = importlib.util.module_from_spec(spec)
spec.loader.exec_module(updater)

UTC = datetime.timezone.utc

def when(hours):
    return datetime.datetime(2026, 12, 16, 12, 0, tzinfo=UTC) + datetime.timedelta(hours=hours)

def iso(dt):
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")

def upstream_release(tag, published, rid=None, draft=False, prerelease=False, assets=True):
    r = {
        "id": rid or abs(hash(tag)) % 100000,
        "tag_name": tag,
        "published_at": iso(published),
        "draft": draft,
        "prerelease": prerelease,
        "assets": [{"name": "sd3.zip"}] if assets else [],
    }
    return r

class ParseTests(unittest.TestCase):
    def test_upstream_tag(self):
        self.assertEqual(updater.parse_upstream_tag("v0.4.66"), (0, 4, 66))
        self.assertEqual(updater.parse_upstream_tag("0.4.67"), (0, 4, 67))
        for bad in ("v0.4.66-1", "v0.4", "nightly", "", None):
            self.assertIsNone(updater.parse_upstream_tag(bad))

    def test_version(self):
        self.assertEqual(updater.parse_version("0.4.66-1\n"), ((0, 4, 66), 1))
        for bad in ("0.4.66", "v0.4.66-1", "0.4.66-0-1", ""):
            self.assertIsNone(updater.parse_version(bad))

    def test_sha256sums(self):
        text = "a" * 64 + "  D3RPC-linux.zip\n" + "b" * 64 + "  D3RPC-windows.zip\n"
        sums = updater.parse_sha256sums(text)
        self.assertEqual(sums["D3RPC-linux.zip"], "a" * 64)
        self.assertEqual(sums["D3RPC-windows.zip"], "b" * 64)
        self.assertEqual(updater.parse_sha256sums("junk\n"), {})

class UpstreamChoiceTests(unittest.TestCase):
    def test_ignores_drafts_and_prereleases(self):
        releases = [
            upstream_release("v0.4.66", when(-10)),
            upstream_release("v0.4.67-draft", when(-1), draft=True),
            upstream_release("v0.4.67-rc1", when(-1), prerelease=True),
        ]
        newest, previous = updater.choose_upstream(releases)
        self.assertEqual(newest["tag_name"], "v0.4.66")
        self.assertIsNone(previous)

    def test_newest_by_version_and_previous(self):
        releases = [
            upstream_release("v0.4.9", when(-30)),
            upstream_release("v0.4.10", when(-20)),
            upstream_release("v0.4.66", when(-10)),
        ]
        newest, previous = updater.choose_upstream(releases)
        self.assertEqual(newest["tag_name"], "v0.4.66")
        self.assertEqual(previous["tag_name"], "v0.4.10")

    def test_newer_unknown_tag_pauses(self):
        releases = [
            upstream_release("v0.4.66", when(-10)),
            upstream_release("v0.4.67-beta", when(-1)),
        ]
        with self.assertRaises(updater.PauseRequired):
            updater.choose_upstream(releases)

    def test_release_without_assets_pauses(self):
        releases = [upstream_release("v0.4.66", when(-10), assets=False)]
        with self.assertRaises(updater.PauseRequired):
            updater.choose_upstream(releases)

    def test_release_for_base_uses_matching_version(self):
        releases = [
            upstream_release("v0.4.66", when(-30)),
            upstream_release("v0.4.67", when(-1)),
        ]
        self.assertEqual(updater.upstream_release_for_base(releases, "0.4.66")["tag_name"],
                         "v0.4.66")
        self.assertEqual(updater.upstream_release_for_base(releases, "0.4.67")["tag_name"],
                         "v0.4.67")
        with self.assertRaises(updater.PauseRequired):
            updater.upstream_release_for_base(releases, "0.4.99")

class ActionTests(unittest.TestCase):
    def releases(self):
        return [
            upstream_release("v0.4.65", when(-100)),
            upstream_release("v0.4.66", when(-24)),
        ]

    def test_wait_two_hours_after_upstream(self):
        releases = self.releases() + [upstream_release("v0.4.67", when(-1))]
        action = updater.choose_action("0.4.66-1", releases, False, when(0),
                                       when(-100), ["src/recomp/x.cpp"])
        self.assertEqual(action["action"], "none")
        self.assertIn("waiting", action["reason"])

    def test_two_hours_reached_builds_upstream(self):
        releases = self.releases() + [upstream_release("v0.4.67", when(-2))]
        action = updater.choose_action("0.4.66-1", releases, False, when(0),
                                       when(-100), [])
        self.assertEqual(action["action"], "build")
        self.assertEqual(action["mode"], "upstream")
        self.assertEqual(action["target_version"], "0.4.67-1")
        self.assertEqual(action["previous_release"]["tag_name"], "v0.4.66")

    def test_mod_changes_wait_twelve_hours(self):
        action = updater.choose_action("0.4.66-1", self.releases(), False, when(0),
                                       when(-11.9), ["src/recomp/presence.cpp"])
        self.assertEqual(action["action"], "none")
        self.assertIn("12-hour", action["reason"])
        action = updater.choose_action("0.4.66-1", self.releases(), False, when(0),
                                       when(-12), ["src/recomp/presence.cpp"])
        self.assertEqual(action["action"], "build")
        self.assertEqual(action["mode"], "mod")
        self.assertEqual(action["target_version"], "0.4.66-2")

    def test_mod_changes_without_pull_time_pause(self):
        with self.assertRaises(updater.PauseRequired):
            updater.choose_action("0.4.66-1", self.releases(), False, when(0),
                                  None, ["src/recomp/presence.cpp"])

    def test_up_to_date_none(self):
        action = updater.choose_action("0.4.66-1", self.releases(), False, when(0),
                                       when(-24), [])
        self.assertEqual(action["action"], "none")
        self.assertIn("current", action["reason"])

    def test_force(self):
        action = updater.choose_action("0.4.66-1", self.releases(), True, when(0),
                                       when(-24), [])
        self.assertEqual(action["action"], "build")
        self.assertEqual(action["mode"], "force")
        self.assertEqual(action["target_version"], "0.4.66-2")
        releases = self.releases() + [upstream_release("v0.4.67", when(-1))]
        action = updater.choose_action("0.4.66-1", releases, True, when(0),
                                       when(-24), [])
        self.assertEqual(action["target_version"], "0.4.67-1")
        self.assertEqual(action["mode"], "force")

    def test_downgrade_guard_pauses(self):
        releases = [upstream_release("v0.4.65", when(-10))]
        with self.assertRaises(updater.PauseRequired):
            updater.choose_action("0.4.66-1", releases, False, when(0),
                                  when(-100), [])

class WorkflowTriggerTests(unittest.TestCase):
    def test_push_paths_cover_release_paths(self):
        workflow = (ROOT / ".github" / "workflows" / "update.yml").read_text(encoding="utf-8")
        paths = []
        in_push = False
        in_paths = False
        for line in workflow.splitlines():
            if line == "  push:":
                in_push = True
                continue
            if in_push and line == "  schedule:":
                break
            if not in_push:
                continue
            if line.strip() == "paths:":
                in_paths = True
                continue
            if in_paths and line.startswith("      - "):
                paths.append(line[8:].strip())
            elif in_paths and line.strip() and not line.startswith("      "):
                break
        self.assertIn(".github/workflows/update.yml", paths)
        for rel in updater.RELEASE_PATHS:
            covered = False
            for pattern in paths:
                if pattern.endswith("/**"):
                    base = pattern[:-3]
                    if rel == base or rel.startswith(base + "/"):
                        covered = True
                        break
                elif rel == pattern:
                    covered = True
                    break
            self.assertTrue(covered, "push trigger paths miss %s" % rel)

class ReleaseTextTests(unittest.TestCase):
    def test_titles(self):
        self.assertEqual(updater.release_title("v0.4.67"), "D3RPC for NSD3Recomp v0.4.67")
        self.assertEqual(updater.old_release_title("0.4.66-1", "v0.4.66"),
                         "D3RPC build 0.4.66-1 for NSD3Recomp v0.4.66")
        current = {"tag_name": "v0.4.66-1", "name": "D3RPC for NSD3Recomp v0.4.66"}
        old = {"tag_name": "v0.4.66-1", "name": "D3RPC build 0.4.66-1 for NSD3Recomp v0.4.66"}
        wrong = {"tag_name": "v0.4.66-1", "name": "D3RPC build 0.4.65-1 for NSD3Recomp v0.4.66"}
        wrong_upstream = {"tag_name": "v0.4.66-1",
                          "name": "D3RPC for NSD3Recomp v0.4.67"}
        self.assertTrue(updater.title_matches(current, "0.4.66-1"))
        self.assertTrue(updater.title_matches(old, "0.4.66-1"))
        self.assertFalse(updater.title_matches(wrong, "0.4.66-1"))
        self.assertFalse(updater.title_matches(wrong_upstream, "0.4.66-1"))

    def test_notes_and_mod_changes(self):
        body = updater.release_notes(
            "0.4.67-1", "v0.4.67",
            "upstream", ["Fix buttons", "Update sheet JSON"])
        self.assertEqual(
            body,
            "D3RPC build 0.4.67-1 for NSD3Recomp version v0.4.67.\n"
            "\n"
            "Changes:\n"
            "- Updated the D3RPC drop for NSD3Recomp v0.4.67.\n"
            "- Changes made to the D3RPC mod:\n"
            "  - Fix buttons\n"
            "  - Update sheet JSON\n"
            "\n"
            "Install and help: %s\n" % updater.INSTALL_URL)

    def test_notes_up_to_date_mod(self):
        body = updater.release_notes("0.4.66-2", "v0.4.66", "mod", [])
        self.assertIn("Same NSD3Recomp version", body)
        self.assertIn("No D3RPC mod changes", body)
        self.assertNotIn("Updated the D3RPC drop", body)

    def test_pause_file(self):
        text = updater.pause_file_text("bad\nthing happened", "https://run")
        self.assertIn("AUTO UPDATES PAUSED", text)
        self.assertIn("Reason: bad thing happened", text)
        self.assertIn("https://run", text)

    def test_hidden_marker(self):
        self.assertTrue(updater.is_hidden_release({"name": "HIDDEN: D3RPC for NSD3Recomp v1"}))
        self.assertTrue(updater.is_hidden_release(
            {"name": "D3RPC for NSD3Recomp v1", "body": "> **Hidden by the D3RPC updater.** x"}))
        self.assertFalse(updater.is_hidden_release(
            {"name": "D3RPC for NSD3Recomp v1", "body": "ok"}))

    def test_allowed_commit_paths(self):
        self.assertTrue(updater.is_allowed_commit_path("VERSION"))
        self.assertTrue(updater.is_allowed_commit_path("src/recomp/src/host/discord.cpp"))
        self.assertTrue(updater.is_allowed_commit_path("src/windows/host/discord.cpp"))
        self.assertFalse(updater.is_allowed_commit_path("bot/presence.cpp"))
        self.assertFalse(updater.is_allowed_commit_path("src/recomp2/x"))

class FakeGitHub:
    def __init__(self, release, files):
        self.release = release
        self.files = files

    def release_by_id(self, repo, release_id):
        return self.release

    def download_asset(self, asset):
        return self.files[asset["name"]]

def make_release(files, title="D3RPC for NSD3Recomp v0.4.66", body="notes"):
    assets = []
    for i, (name, data) in enumerate(files.items()):
        assets.append({
            "id": i + 1,
            "name": name,
            "size": len(data),
            "url": "https://api.invalid/assets/%d" % (i + 1),
        })
    return {"id": 10, "name": title, "body": body, "assets": assets,
            "tag_name": "v0.4.66-1", "draft": False}

class VerifyReleaseTests(unittest.TestCase):
    def local_files(self):
        return {
            "D3RPC-linux.zip": b"linux",
            "D3RPC-windows.zip": b"windows",
            "D3RPC-assets.zip": b"assets",
            "SHA256SUMS.txt": b"sums",
        }

    def local_info(self, files, tmp):
        info = {}
        for name, data in files.items():
            info[name] = {"size": len(data), "sha": hashlib.sha256(data).hexdigest()}
        return info

    def test_draft_local_verify_ok_and_bad_hash(self):
        files = self.local_files()
        release = make_release(files)
        gh = FakeGitHub(release, files)
        info = self.local_info(files, None)
        self.assertEqual(updater.verify_remote_release(
            gh, release, local_info=info, expected_title=release["name"],
            expected_body=release["body"]), [])
        info["D3RPC-linux.zip"]["sha"] = "0" * 64
        problems = updater.verify_remote_release(
            gh, release, local_info=info, expected_title=release["name"],
            expected_body="other")
        self.assertTrue(any("sha256" in p for p in problems), problems)
        self.assertTrue(any("notes" in p for p in problems), problems)

    def test_tag_mismatch_reported(self):
        files = self.local_files()
        release = make_release(files)
        release["tag_name"] = "untagged-abc"
        gh = FakeGitHub(release, files)
        problems = updater.verify_remote_release(gh, release, expected_tag="v0.4.66-1")
        self.assertTrue(any("tag is" in p for p in problems), problems)

    def test_published_sums_verify(self):
        files = self.local_files()
        sums = []
        for name, data in files.items():
            if name != "SHA256SUMS.txt":
                sums.append("%s  %s" % (hashlib.sha256(data).hexdigest(), name))
        files["SHA256SUMS.txt"] = ("\n".join(sums) + "\n").encode()
        release = make_release(files)
        gh = FakeGitHub(release, files)
        self.assertEqual(updater.verify_remote_release(gh, release), [])
        files["D3RPC-windows.zip"] = b"tampered"
        problems = updater.verify_remote_release(gh, release)
        self.assertTrue(any("D3RPC-windows.zip" in p for p in problems), problems)

    def test_missing_asset_reported(self):
        files = self.local_files()
        release = make_release(files)
        release["assets"] = [a for a in release["assets"] if a["name"] != "D3RPC-assets.zip"]
        gh = FakeGitHub(release, files)
        problems = updater.verify_remote_release(gh, release)
        self.assertTrue(any("asset names" in p for p in problems), problems)
        self.assertTrue(any("SHA256SUMS" in p for p in problems) or any("asset names" in p for p in problems))

    def test_extra_bot_zip_reported(self):
        files = self.local_files()
        files["d3rpc-board.zip"] = b"board"
        sums = []
        for name, data in files.items():
            if name != "SHA256SUMS.txt":
                sums.append("%s  %s" % (hashlib.sha256(data).hexdigest(), name))
        files["SHA256SUMS.txt"] = ("\n".join(sums) + "\n").encode()
        release = make_release(files)
        gh = FakeGitHub(release, files)
        problems = updater.verify_remote_release(gh, release)
        self.assertTrue(any("asset names" in p for p in problems), problems)
        self.assertFalse(updater.is_release_complete(gh, release, "0.4.66-4")[0])

class FakePruneGitHub:
    def __init__(self, releases, tags):
        self._releases = list(releases)
        self._tags = list(tags)
        self.deleted_releases = []
        self.deleted_tags = []

    def releases(self, repo):
        return list(self._releases)

    def delete_release(self, repo, release_id):
        release = next(r for r in self._releases if r["id"] == release_id)
        self.deleted_releases.append(release["tag_name"])
        self._releases = [r for r in self._releases if r["id"] != release_id]

    def tags(self, repo):
        return [{"name": tag} for tag in self._tags]

    def delete_tag(self, repo, tag):
        self.deleted_tags.append(tag)
        self._tags = [name for name in self._tags if name != tag]

class PruneTests(unittest.TestCase):
    def test_prune_keeps_latest_release_and_tag(self):
        releases = [
            {"id": 1, "tag_name": "v0.4.66-1", "draft": False},
            {"id": 2, "tag_name": "v0.4.79-1", "draft": True},
            {"id": 3, "tag_name": "v0.4.80-1", "draft": False},
        ]
        tags = ["v0.4.66-1", "v0.4.79-1", "v0.4.80-1", "keep-me"]
        gh = FakePruneGitHub(releases, tags)
        removed_releases, removed_tags = updater.prune_old_releases(
            gh, updater.DEFAULT_REPO, "v0.4.80-1")
        self.assertEqual(sorted(removed_releases), ["v0.4.66-1", "v0.4.79-1"])
        self.assertEqual(sorted(removed_tags), ["v0.4.66-1", "v0.4.79-1"])
        self.assertEqual([r["tag_name"] for r in gh.releases(updater.DEFAULT_REPO)],
                         ["v0.4.80-1"])
        self.assertEqual([t["name"] for t in gh.tags(updater.DEFAULT_REPO)],
                         ["v0.4.80-1", "keep-me"])
        self.assertEqual(sorted(gh.deleted_tags), ["v0.4.66-1", "v0.4.79-1"])

    def test_prune_refuses_without_keep_release(self):
        gh = FakePruneGitHub(
            [{"id": 1, "tag_name": "untagged-abc", "draft": False}],
            ["v0.4.66-1", "v0.4.80-1"])
        with self.assertRaises(updater.PauseRequired):
            updater.prune_old_releases(gh, updater.DEFAULT_REPO, "v0.4.80-1")
        self.assertEqual(gh.deleted_releases, [])
        self.assertEqual(gh.deleted_tags, [])

    def test_prune_error_stops_and_keeps_remaining_tags(self):
        class RejectingGitHub(FakePruneGitHub):
            def delete_tag(self, repo, tag):
                raise updater.HttpError(422, b"Cannot delete protected tag", tag)

        gh = RejectingGitHub(
            [{"id": 1, "tag_name": "v0.4.80-1"}],
            ["v0.4.66-1", "v0.4.80-1"])
        with self.assertRaises(updater.HttpError):
            updater.prune_old_releases(gh, updater.DEFAULT_REPO, "v0.4.80-1")
        self.assertEqual(gh.deleted_tags, [])

    def test_prune_only_version_tags(self):
        self.assertTrue(updater.is_version_tag("v0.4.80-1"))
        self.assertTrue(updater.is_version_tag("0.4.80-1"))
        self.assertFalse(updater.is_version_tag("v0.4.80"))
        self.assertFalse(updater.is_version_tag("nightly"))
        self.assertFalse(updater.is_version_tag("v0.4.80-1-rc"))

class DeleteApiTests(unittest.TestCase):
    def fake_gh(self, responses):
        gh = updater.GitHub("token")
        calls = []

        def request(method, url, **kwargs):
            calls.append((method, url))
            status, body = responses.pop(0) if responses else (204, b"")
            return status, {}, body

        gh.request = request
        return gh, calls

    def test_delete_release_and_tag(self):
        gh, calls = self.fake_gh([])
        gh.delete_release("o/r", 12)
        gh.delete_tag("o/r", "v0.4.77-9")
        self.assertEqual(calls[0], ("DELETE", "https://api.github.com/repos/o/r/releases/12"))
        self.assertEqual(calls[1], ("DELETE",
                                   "https://api.github.com/repos/o/r/git/refs/tags/v0.4.77-9"))

    def test_delete_missing_is_ok(self):
        gh, _ = self.fake_gh([(404, b""), (422, b'{"message": "Reference does not exist"}')])
        gh.delete_release("o/r", 12)
        gh.delete_tag("o/r", "v0.4.77-9")

    def test_delete_protected_tag_raises(self):
        gh, _ = self.fake_gh([(422, b'{"message": "Cannot delete protected tag"}')])
        with self.assertRaises(updater.HttpError):
            gh.delete_tag("o/r", "v0.4.77-9")

    def test_delete_error_raises(self):
        gh, _ = self.fake_gh([(403, b"")])
        with self.assertRaises(updater.HttpError):
            gh.delete_release("o/r", 12)

class VersionMarkTests(unittest.TestCase):
    def test_set_version_updates_header_and_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            header = root / updater.VERSION_HEADER
            header.parent.mkdir(parents=True)
            header.write_text(updater.version_header_text("0.4.77-3"), encoding="utf-8")
            manifest = {
                "format": 1,
                "release": "0.4.77-3",
                "add": [{"path": updater.VERSION_HEADER,
                         "sha256": "old"}],
                "block": [], "anchor": [], "setting": [],
            }
            patches = root / "PATCHES.json"
            patches.write_text(json.dumps(manifest), encoding="utf-8")
            updater.set_version(root, "0.4.77-4")
            self.assertEqual((root / "VERSION").read_text(encoding="utf-8"), "0.4.77-4\n")
            text = header.read_text(encoding="utf-8")
            self.assertEqual(text, updater.version_header_text("0.4.77-4"))
            data = json.loads(patches.read_text(encoding="utf-8"))
            self.assertEqual(data["release"], "0.4.77-4")
            self.assertEqual(data["add"][0]["sha256"],
                             hashlib.sha256(text.encode("utf-8")).hexdigest())

class ReleasePathsTests(unittest.TestCase):
    def test_tools_and_installers_are_release_paths(self):
        for rel in ("tools/d3rpc.py", "tools/windows", "tools/install.sh", "tools/install.ps1", "tools/install.cmd"):
            self.assertIn(rel, updater.RELEASE_PATHS)

    def test_package_tools_are_release_paths(self):
        for rel in ("tools/package.sh", "tools/make-zip.py", "tools/network_manifest.py"):
            self.assertIn(rel, updater.RELEASE_PATHS)
        for rel in ("docs/quick-start.md", "docs/assets.md"):
            self.assertIn(rel, updater.RELEASE_PATHS)

    def test_bot_source_is_not_a_release_path(self):
        self.assertNotIn("bot", updater.RELEASE_PATHS)
        self.assertNotIn("d3rpc-board.zip", updater.EXPECTED_ASSETS)

if __name__ == "__main__":
    unittest.main()
