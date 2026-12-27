#!/usr/bin/env python3
import datetime
import hashlib
import importlib.util
import json
import os
import pathlib
import subprocess
import tempfile
import unittest
import urllib.parse
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("d3rpc_updater", ROOT / "tools" / "updater.py")
updater = importlib.util.module_from_spec(spec)
spec.loader.exec_module(updater)

UTC = datetime.timezone.utc
ASSETS = list(updater.EXPECTED_ASSETS)

def iso(dt):
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")

def make_files(version):
    files = {
        "D3RPC-linux.zip": ("linux " + version).encode(),
        "D3RPC-windows.zip": ("windows " + version).encode(),
        "D3RPC-assets.zip": ("assets " + version).encode(),
    }
    sums = "\n".join("%s  %s" % (hashlib.sha256(data).hexdigest(), name)
                     for name, data in files.items()) + "\n"
    files["SHA256SUMS.txt"] = sums.encode()
    return files

class FakeGitHub:
    def __init__(self, our_releases, upstream_releases, commits):
        self.token = "test-token"
        self.releases_by_repo = {
            updater.DEFAULT_REPO: our_releases,
            updater.DEFAULT_UPSTREAM: upstream_releases,
        }
        self.commits = dict(commits)
        self.next_release_id = 1000
        self.next_asset_id = 1
        self.asset_data = {}
        self.asset_release = {}
        self.events = []
        self.publish_response_loss = False
        self.corrupt_on_publish = False
        self.corrupt_upload_name = None
        self.tags_by_repo = {}
        for repo, releases in self.releases_by_repo.items():
            tags = []
            for release in releases:
                tag = release.get("tag_name")
                if tag and tag not in tags:
                    tags.append(tag)
                for asset in list(release.get("assets", [])):
                    if "data" in asset:
                        data = asset.pop("data")
                        self.asset_data[asset["id"]] = data
                        self.asset_release[asset["id"]] = release["id"]
            self.tags_by_repo[repo] = tags

    def releases(self, repo):
        return list(self.releases_by_repo[repo])

    def tags(self, repo):
        return [{"name": tag} for tag in self.tags_by_repo.get(repo, [])]

    def _find_release(self, release_id):
        for releases in self.releases_by_repo.values():
            for release in releases:
                if release.get("id") == release_id:
                    return release
        return None

    def release_by_id(self, repo, release_id):
        return self._find_release(release_id)

    def create_release(self, repo, payload):
        release = {
            "id": self.next_release_id,
            "tag_name": payload.get("tag_name"),
            "name": payload.get("name"),
            "body": payload.get("body"),
            "draft": bool(payload.get("draft", False)),
            "prerelease": bool(payload.get("prerelease", False)),
            "assets": [],
            "html_url": "https://github.test/%s/releases/%s" % (repo, payload.get("tag_name")),
            "published_at": None,
        }
        self.next_release_id += 1
        self.releases_by_repo[repo].append(release)
        self.events.append(("create", release["tag_name"], release["draft"]))
        return release

    def update_release(self, repo, release_id, payload):
        release = self._find_release(release_id)
        if release is None:
            raise updater.TransientFailure("fake release %s not found" % release_id)
        if "name" in payload:
            release["name"] = payload["name"]
        if "body" in payload:
            release["body"] = payload["body"]
        if "prerelease" in payload:
            release["prerelease"] = bool(payload["prerelease"])
        if "draft" in payload:
            was_draft = release["draft"]
            release["draft"] = bool(payload["draft"])
            if was_draft and not release["draft"]:
                release["published_at"] = iso(updater.utcnow())
                tag = release.get("tag_name")
                tags = self.tags_by_repo.setdefault(updater.DEFAULT_REPO, [])
                if tag and tag not in tags:
                    tags.append(tag)
                self.events.append(("publish", release["tag_name"]))
                if self.corrupt_on_publish:
                    for asset in release["assets"]:
                        if asset["name"] != "SHA256SUMS.txt":
                            data = self.asset_data[asset["id"]] + b"corrupt"
                            self.asset_data[asset["id"]] = data
                            asset["size"] = len(data)
                            break
                if self.publish_response_loss:
                    self.publish_response_loss = False
                    raise updater.TransientFailure("simulated lost publish response")
            elif not was_draft and release["draft"]:
                self.events.append(("hide", release["tag_name"]))
        if payload.get("name", "").startswith(updater.HIDDEN_PREFIX):
            release["_hidden"] = True
        return release

    def delete_asset(self, repo, asset_id):
        release = self._find_release(self.asset_release.get(asset_id))
        if release is not None:
            release["assets"] = [a for a in release["assets"] if a["id"] != asset_id]
        self.asset_data.pop(asset_id, None)
        self.asset_release.pop(asset_id, None)

    def delete_release(self, repo, release_id):
        release = self._find_release(release_id)
        if release is None:
            return
        for asset in list(release.get("assets", [])):
            self.delete_asset(repo, asset["id"])
        self.releases_by_repo[repo] = [r for r in self.releases_by_repo[repo]
                                       if r["id"] != release_id]
        self.events.append(("delete_release", release.get("tag_name")))

    def delete_tag(self, repo, tag):
        tags = self.tags_by_repo.setdefault(repo, [])
        if tag in tags:
            tags.remove(tag)
        self.events.append(("delete_tag", tag))

    def upload_asset(self, repo, release_id, name, path):
        release = self._find_release(release_id)
        data = pathlib.Path(path).read_bytes()
        if self.corrupt_upload_name == name:
            data = data + b"corrupt"
        asset_id = self.next_asset_id
        self.next_asset_id += 1
        asset = {
            "id": asset_id,
            "name": name,
            "size": len(data),
            "url": "https://api.test/assets/%d" % asset_id,
        }
        self.asset_data[asset_id] = data
        self.asset_release[asset_id] = release_id
        release["assets"].append(asset)
        self.events.append(("upload", name, release["tag_name"], release["draft"]))
        return asset

    def download_asset(self, asset):
        release = self._find_release(self.asset_release.get(asset["id"]))
        self.events.append(("download", asset["name"],
                            release["tag_name"] if release else "?",
                            release["draft"] if release else None))
        return self.asset_data[asset["id"]]

    def get(self, path, missing_ok=False):
        path = urllib.parse.unquote(path)
        prefix = "/repos/%s/git/ref/tags/" % updater.DEFAULT_UPSTREAM
        if path.startswith(prefix):
            tag = path[len(prefix):]
            sha = self.commits.get(tag)
            if sha is None:
                if missing_ok:
                    return None
                raise updater.HttpError(404, b"not found", path)
            return {"object": {"type": "commit", "sha": sha}}
        if path.startswith("/repos/%s/commits" % updater.DEFAULT_DECOMP):
            return [{"sha": "decomp-commit"}]
        raise AssertionError("fake GitHub got an unexpected GET: " + path)

class UpdaterRunTests(unittest.TestCase):
    def setUp(self):
        tmp_base = os.environ.get("D3RPC_TEST_TMP") or None
        self.tmp = tempfile.TemporaryDirectory(prefix="d3rpc-updater-e2e-", dir=tmp_base)
        self.root = pathlib.Path(self.tmp.name)
        self.remote = self.root / "remote.git"
        self.repo = self.root / "repo"
        self.now = datetime.datetime(2026, 12, 16, 12, 0, tzinfo=UTC)
        self.git_env = os.environ.copy()
        self.git_env.update(updater.GIT_ENV)
        self._git(["init", "--bare", "--quiet", str(self.remote)], cwd=self.root)
        self._git(["symbolic-ref", "HEAD", "refs/heads/main"], cwd=self.remote)
        self._git(["init", "--quiet", "-b", "main", str(self.repo)], cwd=self.root)
        self._git(["remote", "add", "origin", str(self.remote)], cwd=self.repo)
        (self.repo / "VERSION").write_text("0.4.66-1\n", encoding="utf-8")
        (self.repo / "src/recomp/src/host").mkdir(parents=True)
        (self.repo / "src/recomp/src/host/discord.cpp").write_text("old\n", encoding="utf-8")
        (self.repo / "blocks").mkdir()
        (self.repo / "blocks/smoke.txt").write_text("// D3RPC-BEGIN:smoke\nx\n// D3RPC-END:smoke\n", encoding="utf-8")
        (self.repo / "PATCHES.json").write_text(
            '{"format": 1, "release": "0.4.66-1", "add": [], "block": [], "anchor": [], "setting": []}\n',
            encoding="utf-8")
        (self.repo / "src/windows/host").mkdir(parents=True)
        (self.repo / "src/windows/host/discord.cpp").write_text("old\n", encoding="utf-8")
        (self.repo / "src/recomp/buttons.txt").write_text("old\n", encoding="utf-8")
        self._commit("Initial D3RPC", hours_ago=24)
        self._git(["tag", "v0.4.66-1"], cwd=self.repo)
        self._git(["push", "--quiet", "-u", "origin", "main"], cwd=self.repo)
        self._git(["push", "--quiet", "origin", "v0.4.66-1"], cwd=self.repo)
        (self.repo / "src/recomp/buttons.txt").write_text("new\n", encoding="utf-8")
        self._commit("Fix buttons", hours_ago=1)
        self._git(["push", "--quiet", "origin", "main"], cwd=self.repo)
        self.start_sha = self._git(["rev-parse", "HEAD"], cwd=self.repo).strip()

        current_files = make_files("0.4.66-1")
        self.current_release = self.make_release(
            100, "AbyssalEntity/D3RPC", "v0.4.66-1",
            "D3RPC build 0.4.66-1 for NSD3Recomp v0.4.66", current_files,
            draft=False, published=self.now - datetime.timedelta(hours=20))
        self.upstream_previous = self.make_upstream(
            201, "v0.4.66", self.now - datetime.timedelta(hours=30))
        self.upstream_new = self.make_upstream(
            200, "v0.4.67", self.now - datetime.timedelta(hours=3))
        self.gh = FakeGitHub(
            [self.current_release],
            [self.upstream_previous, self.upstream_new],
            {"v0.4.66": "commit-0.4.66", "v0.4.67": "commit-0.4.67"},
        )
        self.calls = {"sync": [], "tests": []}

    def tearDown(self):
        self.tmp.cleanup()

    def _git(self, args, cwd):
        env = self.git_env.copy()
        r = subprocess.run(["git"] + args, cwd=str(cwd), env=env,
                           text=True, capture_output=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r.stdout

    def _commit(self, message, hours_ago):
        date = (self.now - datetime.timedelta(hours=hours_ago)).strftime("%Y-%m-%dT%H:%M:%SZ")
        env = self.git_env.copy()
        env["GIT_AUTHOR_DATE"] = date
        env["GIT_COMMITTER_DATE"] = date
        self._git(["add", "-A"], cwd=self.repo)
        r = subprocess.run(["git", "commit", "-q", "-m", message], cwd=str(self.repo),
                           env=env, text=True, capture_output=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def make_release(self, rid, repo, tag, title, files, draft, published=None):
        release = {
            "id": rid,
            "tag_name": tag,
            "name": title,
            "body": "D3RPC build notes\n",
            "draft": draft,
            "prerelease": False,
            "published_at": iso(published) if published else None,
            "html_url": "https://github.com/%s/releases/tag/%s" % (repo, tag),
            "assets": [],
        }
        for i, (name, data) in enumerate(sorted(files.items()), start=1):
            release["assets"].append({
                "id": rid * 100 + i,
                "name": name,
                "size": len(data),
                "url": "https://api.test/initial/%s" % name,
                "data": data,
            })
        return release

    def make_upstream(self, rid, tag, published):
        return {
            "id": rid,
            "tag_name": tag,
            "name": "NSD3Recomp " + tag,
            "body": "",
            "draft": False,
            "prerelease": False,
            "published_at": iso(published),
            "assets": [{"id": rid * 10, "name": "NSD3Recomp.zip", "size": 1, "url": "x"}],
        }

    def fake_clone_pinned(self, repo, tag, commit, dest, label):
        path = pathlib.Path(dest)
        path.mkdir(parents=True, exist_ok=True)
        (path / "CMakeLists.txt").write_text("cmake\n", encoding="utf-8")
        (path / "src").mkdir(exist_ok=True)
        return path

    def fake_clone_commit(self, repo, commit, dest, label):
        path = pathlib.Path(dest)
        (path / "src/X").mkdir(parents=True, exist_ok=True)
        return path

    def fake_sync_drop(self, repo, upstream_dir, decomp_dir):
        self.calls["sync"].append(pathlib.Path(upstream_dir).name)
        path = pathlib.Path(repo) / "src/recomp/synced.txt"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(pathlib.Path(upstream_dir).name + "\n", encoding="utf-8")

    def fake_run_tests(self, repo, upstream_dir, env, full=True):
        self.calls["tests"].append((pathlib.Path(upstream_dir).name, full))
        self.assertIn("PYTHONDONTWRITEBYTECODE", env)

    def fake_build_artifacts(self, repo, dist_dir, env):
        dist_dir = pathlib.Path(dist_dir)
        dist_dir.mkdir(parents=True, exist_ok=True)
        version = (pathlib.Path(repo) / "VERSION").read_text(encoding="utf-8").strip()
        files = make_files(version)
        info = {}
        for name, data in files.items():
            path = dist_dir / name
            path.write_bytes(data)
            info[name] = {"path": path, "size": len(data),
                          "sha": hashlib.sha256(data).hexdigest()}
        return info

    def run_main(self):
        env_patch = {
            "GITHUB_TOKEN": "test-token",
            "GITHUB_REPOSITORY": updater.DEFAULT_REPO,
            "GITHUB_EVENT_NAME": "workflow_dispatch",
            "GITHUB_STEP_SUMMARY": str(self.root / "summary.md"),
            "RUNNER_TEMP": str(self.root),
            "TMPDIR": str(self.root),
        }
        cwd = os.getcwd()
        os.chdir(self.repo)
        try:
            with mock.patch.dict(os.environ, env_patch, clear=False):
                with mock.patch.multiple(
                        updater,
                        GitHub=lambda token: self.gh,
                        clone_pinned=self.fake_clone_pinned,
                        clone_commit=self.fake_clone_commit,
                        decomp_commit_at=lambda gh, decomp, when: "decomp-commit",
                        sync_drop=self.fake_sync_drop,
                        run_tests=self.fake_run_tests,
                        build_artifacts=self.fake_build_artifacts):
                    return updater.main([
                        "--now", iso(self.now),
                        "--repo", updater.DEFAULT_REPO,
                        "--upstream", updater.DEFAULT_UPSTREAM,
                        "--decomp", updater.DEFAULT_DECOMP,
                    ])
        finally:
            os.chdir(cwd)

    def remote_file(self, path):
        self._git(["fetch", "--quiet", "origin"], cwd=self.repo)
        return self._git(["show", "origin/main:" + path], cwd=self.repo)

    def test_run_draft_upload_verify_and_publish(self):
        rc = self.run_main()
        self.assertEqual(rc, 0)
        self.assertEqual(self.remote_file("VERSION").strip(), "0.4.67-1")
        patches = json.loads(self.remote_file("PATCHES.json"))
        self.assertEqual(patches["release"], "0.4.67-1")
        tag_sha = self._git(["rev-parse", "v0.4.67-1^{commit}"], cwd=self.repo).strip()
        self.assertEqual(tag_sha, self._git(["rev-parse", "origin/main"], cwd=self.repo).strip())
        self.assertNotEqual(tag_sha, self.start_sha)
        self.assertEqual((self.repo / "src/recomp/synced.txt").read_text().strip(),
                         "upstream-new")
        self.assertEqual(self.calls["sync"], ["upstream-previous", "upstream-new"])
        self.assertEqual(self.calls["tests"],
                         [("upstream-previous", False), ("upstream-new", True)])

        releases = [r for r in self.gh.releases(updater.DEFAULT_REPO)
                    if r["tag_name"] == "v0.4.67-1"]
        self.assertEqual(len(releases), 1)
        release = releases[0]
        self.assertFalse(release["draft"])
        self.assertEqual(release["name"], "D3RPC for NSD3Recomp v0.4.67")
        self.assertIn("D3RPC build 0.4.67-1 for NSD3Recomp version v0.4.67.", release["body"])
        self.assertNotIn("releases/tag", release["body"])
        self.assertIn("Fix buttons", release["body"])
        self.assertEqual(sorted(a["name"] for a in release["assets"]), sorted(ASSETS))

        uploads = [e for e in self.gh.events if e[0] == "upload" and e[2] == "v0.4.67-1"]
        self.assertEqual(sorted(e[1] for e in uploads), sorted(ASSETS))
        self.assertTrue(all(e[3] is True for e in uploads))
        publish_index = next(i for i, e in enumerate(self.gh.events)
                             if e[0] == "publish" and e[1] == "v0.4.67-1")
        draft_downloads = [i for i, e in enumerate(self.gh.events)
                           if e[0] == "download" and e[2] == "v0.4.67-1" and e[3] is True]
        public_downloads = [i for i, e in enumerate(self.gh.events)
                            if e[0] == "download" and e[2] == "v0.4.67-1" and e[3] is False]
        self.assertTrue(draft_downloads and all(i < publish_index for i in draft_downloads))
        self.assertTrue(public_downloads and all(i > publish_index for i in public_downloads))
        self.assertEqual([r["tag_name"] for r in self.gh.releases(updater.DEFAULT_REPO)],
                         ["v0.4.67-1"])
        self.assertEqual(self.gh.tags_by_repo[updater.DEFAULT_REPO], ["v0.4.67-1"])
        self.assertIn(("delete_release", "v0.4.66-1"), self.gh.events)
        self.assertIn(("delete_tag", "v0.4.66-1"), self.gh.events)
        delete_index = min(i for i, e in enumerate(self.gh.events)
                           if e[0] == "delete_release")
        self.assertGreater(delete_index, publish_index)
        self.assertFalse((self.repo / updater.PAUSE_PATH).exists())

    def test_noop_run_prunes_old_releases_and_tags(self):
        old_release = self.make_release(
            99, updater.DEFAULT_REPO, "v0.4.65-1",
            "D3RPC for NSD3Recomp v0.4.65", make_files("0.4.65-1"),
            draft=False, published=self.now - datetime.timedelta(hours=48))
        self.gh.releases_by_repo[updater.DEFAULT_REPO].append(old_release)
        tags = self.gh.tags_by_repo[updater.DEFAULT_REPO]
        tags[0:0] = ["v0.4.65-1", "v0.4.64-1"]
        self.now = self.now - datetime.timedelta(hours=2)
        rc = self.run_main()
        self.assertEqual(rc, 0)
        self.assertEqual([r["tag_name"] for r in self.gh.releases(updater.DEFAULT_REPO)],
                         ["v0.4.66-1"])
        self.assertEqual(tags, ["v0.4.66-1"])
        self.assertIn(("delete_release", "v0.4.65-1"), self.gh.events)
        self.assertIn(("delete_tag", "v0.4.65-1"), self.gh.events)
        self.assertIn(("delete_tag", "v0.4.64-1"), self.gh.events)
        self.assertNotIn("publish", [e[0] for e in self.gh.events])
        self.assertFalse((self.repo / updater.PAUSE_PATH).exists())

    def test_publish_response_loss_verifies_public_release(self):
        self.gh.publish_response_loss = True
        rc = self.run_main()
        self.assertEqual(rc, 0)
        releases = [r for r in self.gh.releases(updater.DEFAULT_REPO)
                    if r["tag_name"] == "v0.4.67-1"]
        self.assertEqual(len(releases), 1)
        self.assertFalse(releases[0]["draft"])
        self.assertFalse((self.repo / updater.PAUSE_PATH).exists())
        self.assertNotIn("hide", [e[0] for e in self.gh.events])
        self.assertTrue(any(e[0] == "publish" and e[1] == "v0.4.67-1"
                            for e in self.gh.events))

    def test_post_publish_verification_failure_auto_hides_and_pauses(self):
        self.gh.corrupt_on_publish = True
        rc = self.run_main()
        self.assertEqual(rc, 1)
        release = [r for r in self.gh.releases(updater.DEFAULT_REPO)
                   if r["tag_name"] == "v0.4.67-1"][0]
        self.assertTrue(release["draft"])
        self.assertTrue(release["name"].startswith(updater.HIDDEN_PREFIX))
        self.assertIn(updater.HIDDEN_MARK, release["body"])
        self.assertTrue(any(e[0] == "hide" and e[1] == "v0.4.67-1"
                            for e in self.gh.events))
        pause = self.remote_file(updater.PAUSE_PATH)
        self.assertIn("AUTO UPDATES PAUSED", pause)
        self.assertIn("failed verification", pause)
        self.assertIn("v0.4.66-1", [r["tag_name"] for r in
                                   self.gh.releases(updater.DEFAULT_REPO)])
        self.assertIn("v0.4.66-1", self.gh.tags_by_repo[updater.DEFAULT_REPO])
        self.assertNotIn("delete_release", [e[0] for e in self.gh.events])
        self.assertNotIn("delete_tag", [e[0] for e in self.gh.events])

    def test_draft_verification_failure_never_publishes_and_auto_hides(self):
        self.gh.corrupt_upload_name = "D3RPC-linux.zip"
        rc = self.run_main()
        self.assertEqual(rc, 1)
        release = [r for r in self.gh.releases(updater.DEFAULT_REPO)
                   if r["tag_name"] == "v0.4.67-1"][0]
        self.assertTrue(release["draft"])
        self.assertTrue(release["name"].startswith(updater.HIDDEN_PREFIX))
        self.assertIn(updater.HIDDEN_MARK, release["body"])
        self.assertNotIn("publish", [e[0] for e in self.gh.events])
        pause = self.remote_file(updater.PAUSE_PATH)
        self.assertIn("failed verification", pause)
        self.assertIn("v0.4.66-1", [r["tag_name"] for r in
                                   self.gh.releases(updater.DEFAULT_REPO)])
        self.assertIn("v0.4.66-1", self.gh.tags_by_repo[updater.DEFAULT_REPO])
        self.assertNotIn("delete_release", [e[0] for e in self.gh.events])
        self.assertNotIn("delete_tag", [e[0] for e in self.gh.events])

    def test_pause_commit_lands_on_moved_remote_main(self):
        other = self.root / "other"
        self._git(["clone", "--quiet", str(self.remote), str(other)], cwd=self.root)
        (other / "docs").mkdir()
        (other / "docs/moved.txt").write_text("moved\n", encoding="utf-8")
        self._git(["add", "-A"], cwd=other)
        self._git(["commit", "-q", "-m", "Move main"], cwd=other)
        self._git(["push", "--quiet", "origin", "main"], cwd=other)
        moved_sha = self._git(["rev-parse", "HEAD"], cwd=other).strip()
        self.assertNotEqual(moved_sha, self.start_sha)

        self.assertTrue(updater.write_pause_file(self.repo, "moved remote test"))
        remote_main = self._git(["ls-remote", "origin", "refs/heads/main"],
                                cwd=self.repo).split()[0]
        self.assertNotEqual(remote_main, moved_sha)
        self.assertEqual(self._git(["rev-parse", "origin/main^"], cwd=self.repo).strip(),
                         moved_sha)
        self.assertIn("moved remote test", self.remote_file(updater.PAUSE_PATH))

if __name__ == "__main__":
    unittest.main()
