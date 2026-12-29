#!/usr/bin/env python3
"""Follow NSD3Recomp releases and publish D3RPC safely.

Only published stable vX.Y.Z upstream releases are used. Wait 2 hours after an
upstream release, or 12 hours after the last upstream pull for D3RPC-only
changes. A failed check pauses auto updates; transient network or push errors
fail the run without pausing.
"""
import argparse
import datetime
import hashlib
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_REPO = "AbyssalEntity/D3RPC"
DEFAULT_UPSTREAM = "loremipsum1077/NSD3Recomp"
DEFAULT_DECOMP = "loremipsum1077/NSDiablo3Decomp"
PAUSE_PATH = ".github/updater-pause.txt"

WAIT_UPSTREAM = datetime.timedelta(hours=2)
WAIT_MOD_ONLY = datetime.timedelta(hours=12)

EXPECTED_ASSETS = [
    "D3RPC-linux.zip",
    "D3RPC-windows.zip",
    "D3RPC-assets.zip",
    "SHA256SUMS.txt",
]
RELEASE_PATHS = [
    "VERSION",
    "PATCHES.json",
    "blocks",
    "src/recomp",
    "src/windows",
    "settings",
    "assets",
    "docs/quick-start.md",
    "docs/assets.md",
    "LICENSE",
    "NOTICE.txt",
    "tools/check.sh",
    "tools/find-data.sh",
    "tools/settings.sh",
    "tools/doctor.sh",
    "tools/d3rpc.py",
    "tools/d3_data.py",
    "tools/windows",
    "tools/install.sh",
    "tools/install.ps1",
    "tools/install.cmd",
    "tools/package.sh",
    "tools/make-zip.py",
    "tools/overlay.py",
    "tools/make_manifest.py",
    "tools/network_manifest.py",
]
MOD_CHANGE_PATHS = [p for p in RELEASE_PATHS if p != "VERSION"]
INSTALL_URL = "https://github.com/AbyssalEntity/D3RPC/blob/main/docs/install.md"
HIDDEN_PREFIX = "HIDDEN: "
HIDDEN_MARK = "Hidden by the D3RPC updater."
GIT_ENV = {
    "GIT_AUTHOR_NAME": "D3RPC updater",
    "GIT_AUTHOR_EMAIL": "d3rpc-updater@users.noreply.github.com",
    "GIT_COMMITTER_NAME": "D3RPC updater",
    "GIT_COMMITTER_EMAIL": "d3rpc-updater@users.noreply.github.com",
}

TAG_RE = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)$")
VERSION_RE = re.compile(r"^(\d+\.\d+\.\d+)-(\d+)$")

class PauseRequired(Exception):

    def __init__(self, reason, hide_release_id=None):
        super().__init__(reason)
        self.reason = reason
        self.hide_release_id = hide_release_id

class TransientFailure(Exception):
    pass

class TestFailure(PauseRequired):
    pass

class HttpError(Exception):
    def __init__(self, status, body, url):
        self.status = status
        self.body = body
        self.url = url
        snippet = body[:400].decode("utf-8", "replace") if isinstance(body, bytes) else str(body)[:400]
        super().__init__("HTTP %s for %s: %s" % (status, url, snippet))

def utcnow():
    return datetime.datetime.now(datetime.timezone.utc)

def parse_time(text):
    if not text:
        raise ValueError("missing time")
    return datetime.datetime.fromisoformat(text.replace("Z", "+00:00")).astimezone(datetime.timezone.utc)

def format_time(dt):
    return dt.astimezone(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

def parse_upstream_tag(tag):
    m = TAG_RE.match(tag or "")
    return tuple(int(x) for x in m.groups()) if m else None

def parse_version(text):
    m = VERSION_RE.match((text or "").strip())
    if not m:
        return None
    return tuple(int(x) for x in m.group(1).split(".")), int(m.group(2))

def base_text(base):
    return "%d.%d.%d" % base

def stable_releases(releases):
    return [
        r for r in releases
        if not r.get("draft") and not r.get("prerelease")
    ]

def choose_upstream(releases):
    good = []
    bad = []
    for r in stable_releases(releases):
        version = parse_upstream_tag(r.get("tag_name", ""))
        if version is None:
            bad.append(r)
        else:
            good.append((version, r))
    if not good:
        raise PauseRequired("no published stable NSD3Recomp release with a vX.Y.Z tag was found")
    good.sort(key=lambda item: (item[0], r_time(item[1])))
    newest_version, newest = good[-1]
    newest_time = r_time(newest)
    for r in bad:
        if r_time(r) > newest_time:
            raise PauseRequired(
                "newest published NSD3Recomp release has an unknown tag format: %s"
                % r.get("tag_name"))
    if not newest.get("assets"):
        raise PauseRequired(
            "NSD3Recomp release %s has no release files yet" % newest.get("tag_name"))
    previous = good[-2][1] if len(good) > 1 else None
    return newest, previous

def r_time(release):
    try:
        return parse_time(release.get("published_at") or release.get("created_at"))
    except ValueError:
        return datetime.datetime.min.replace(tzinfo=datetime.timezone.utc)

def choose_action(current_version, upstream_releases, force, now, last_pull, pending_paths):
    parsed = parse_version(current_version)
    if not parsed:
        raise PauseRequired("VERSION is not in X.Y.Z-N form: %r" % current_version)
    cur_base, cur_rev = parsed
    cur_tuple = tuple(int(x) for x in base_text(cur_base).split("."))

    newest, previous = choose_upstream(upstream_releases)
    up_tag = newest["tag_name"]
    up_tuple = parse_upstream_tag(up_tag)
    up_base = base_text(up_tuple)

    if up_tuple < cur_tuple:
        raise PauseRequired(
            "upstream release %s is older than D3RPC base %s (downgrade guard)"
            % (up_tag, base_text(cur_base)))

    def build(mode, target, reason):
        return {
            "action": "build",
            "mode": mode,
            "target_version": target,
            "upstream_release": newest,
            "previous_release": previous,
            "reason": reason,
        }

    if force:
        if up_tuple > cur_tuple:
            return build("force", "%s-1" % up_base,
                         "forced run; using upstream %s" % up_tag)
        return build("force", "%s-%d" % (base_text(cur_base), cur_rev + 1),
                     "forced run; same upstream %s" % up_tag)

    if up_tuple > cur_tuple:
        age = now - r_time(newest)
        if age < WAIT_UPSTREAM:
            remaining = WAIT_UPSTREAM - age
            return {
                "action": "none",
                "reason": "waiting %s after NSD3Recomp %s (published %s; %d min left)"
                          % (WAIT_UPSTREAM, up_tag, format_time(r_time(newest)),
                             int(remaining.total_seconds() // 60) + 1),
                "upstream_release": newest,
                "previous_release": previous,
            }
        return build("upstream", "%s-1" % up_base,
                     "NSD3Recomp %s is new" % up_tag)

    if pending_paths:
        if last_pull is None:
            raise PauseRequired(
                "D3RPC has changes since the last release but the last upstream pull "
                "time cannot be found")
        age = now - last_pull
        if age < WAIT_MOD_ONLY:
            remaining = WAIT_MOD_ONLY - age
            return {
                "action": "none",
                "reason": "D3RPC mod changes are pending; %d min left of the 12-hour "
                          "wait since the last upstream pull (%s)"
                          % (int(remaining.total_seconds() // 60) + 1, format_time(last_pull)),
                "upstream_release": newest,
                "previous_release": previous,
            }
        return build("mod", "%s-%d" % (base_text(cur_base), cur_rev + 1),
                     "D3RPC mod changes after 12 hours without an upstream pull")

    return {
        "action": "none",
        "reason": "D3RPC %s is current for NSD3Recomp %s and has no remaining changes"
                  % (current_version, up_tag),
        "upstream_release": newest,
        "previous_release": previous,
    }

def release_title(upstream_tag):
    return "D3RPC for NSD3Recomp %s" % upstream_tag

def old_release_title(version, upstream_tag):
    return "D3RPC build %s for NSD3Recomp %s" % (version, upstream_tag)

def title_matches(release, version):
    name = release.get("name") or ""
    tag = release.get("tag_name") or ""
    m = re.match(r"^v?(\d+\.\d+\.\d+)-\d+$", tag)
    if m:
        bases = [m.group(1)]
    else:
        parsed = parse_version(version)
        bases = [base_text(parsed[0])] if parsed else []
    allowed = set()
    for base in bases:
        for t in ("v" + base, base):
            allowed.add(release_title(t))
            allowed.add(old_release_title(version, t))
    return name in allowed

def release_notes(version, upstream_tag, mode, mod_changes):
    lines = [
        "D3RPC build %s for NSD3Recomp version %s." % (version, upstream_tag),
        "",
        "Changes:",
    ]
    if mode == "upstream":
        lines.append("- Updated the D3RPC drop for NSD3Recomp %s." % upstream_tag)
    elif mode == "mod":
        lines.append("- Same NSD3Recomp version; D3RPC mod changes only.")
    elif mode == "repair":
        lines.append("- Published the missing or incomplete files for this version.")
    elif mode == "force":
        lines.append("- Rebuilt this release on a manual forced run.")
    if mod_changes:
        lines.append("- Changes made to the D3RPC mod:")
        for change in mod_changes:
            lines.append("  - %s" % change)
    elif mode in ("upstream", "mod"):
        lines.append("- No D3RPC mod changes since the previous release.")
    lines += [
        "",
        "Install and help: %s" % INSTALL_URL,
    ]
    return "\n".join(lines) + "\n"

def parse_sha256sums(text):
    sums = {}
    for line in (text or "").splitlines():
        line = line.strip()
        if not line:
            continue
        m = re.match(r"^([0-9a-fA-F]{64})\s+\*?(.+)$", line)
        if m:
            sums[m.group(2).strip()] = m.group(1).lower()
    return sums

def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()

def pause_file_text(reason, run_url=""):
    lines = [
        "AUTO UPDATES PAUSED",
        "Time: %s" % format_time(utcnow()),
        "Reason: %s" % " ".join(str(reason).split()),
    ]
    if run_url:
        lines.append("Workflow run: %s" % run_url)
    lines += [
        "",
        "Automatic and manual updater runs stop while this file exists. Fix the cause,",
        "then delete this file on main (or delete it in a commit) to let updates run again.",
        "",
    ]
    return "\n".join(lines)

def is_hidden_release(release):
    name = release.get("name") or ""
    body = release.get("body") or ""
    return name.startswith(HIDDEN_PREFIX) or HIDDEN_MARK in body

class GitHub:
    def __init__(self, token=None, api="https://api.github.com", uploads="https://uploads.github.com"):
        self.token = token
        self.api = api.rstrip("/")
        self.uploads = uploads.rstrip("/")

    def _once(self, method, url, data=None, headers=None, timeout=60):
        req = urllib.request.Request(url, data=data, headers=headers or {}, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.status, resp.headers, resp.read()
        except urllib.error.HTTPError as e:
            body = e.read() if hasattr(e, "read") else b""
            return e.code, e.headers, body

    def request(self, method, url, data=None, headers=None, timeout=60, retries=4):
        h = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "D3RPC-updater",
        }
        if self.token:
            h["Authorization"] = "Bearer " + self.token
        h.update(headers or {})
        last = None
        for attempt in range(retries):
            try:
                status, rh, body = self._once(method, url, data=data, headers=h, timeout=timeout)
                if status in (429, 500, 502, 503, 504) and attempt + 1 < retries:
                    time.sleep(2 ** attempt)
                    continue
                return status, rh, body
            except (urllib.error.URLError, TimeoutError, OSError) as e:
                last = e
                if attempt + 1 < retries:
                    time.sleep(2 ** attempt)
        raise TransientFailure("network error for %s: %s" % (url, last))

    def json(self, method, url, payload=None, missing_ok=False, timeout=60):
        headers = {}
        data = None
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
        status, _, body = self.request(method, url, data=data, headers=headers, timeout=timeout)
        if status == 404 and missing_ok:
            return None
        if not (200 <= status < 300):
            if status >= 500 or status == 429:
                raise TransientFailure("GitHub API HTTP %s for %s" % (status, url))
            raise HttpError(status, body, url)
        if not body:
            return {}
        try:
            return json.loads(body.decode("utf-8"))
        except ValueError as e:
            raise TransientFailure("bad JSON from %s: %s" % (url, e))

    def get(self, path, missing_ok=False):
        return self.json("GET", self.api + path, missing_ok=missing_ok)

    def releases(self, repo):
        out = []
        url = self.api + "/repos/%s/releases?per_page=100" % repo
        while url:
            status, headers, body = self.request("GET", url)
            if status == 404:
                raise PauseRequired("repository %s was not found or the token cannot read it" % repo)
            if not (200 <= status < 300):
                if status >= 500 or status == 429:
                    raise TransientFailure("GitHub API HTTP %s for %s" % (status, url))
                raise HttpError(status, body, url)
            try:
                page = json.loads(body.decode("utf-8"))
            except ValueError as e:
                raise TransientFailure("bad JSON from %s: %s" % (url, e))
            out.extend(page)
            link = headers.get("Link", "")
            m = re.search(r'<([^>]+)>;\s*rel="next"', link)
            url = m.group(1) if m else None
        return out

    def tags(self, repo):
        out = []
        url = self.api + "/repos/%s/tags?per_page=100" % repo
        while url:
            status, headers, body = self.request("GET", url)
            if status == 404:
                raise PauseRequired("repository %s was not found or the token cannot read it" % repo)
            if not (200 <= status < 300):
                if status >= 500 or status == 429:
                    raise TransientFailure("GitHub API HTTP %s for %s" % (status, url))
                raise HttpError(status, body, url)
            try:
                page = json.loads(body.decode("utf-8"))
            except ValueError as e:
                raise TransientFailure("bad JSON from %s: %s" % (url, e))
            out.extend(page)
            link = headers.get("Link", "")
            m = re.search(r'<([^>]+)>;\s*rel="next"', link)
            url = m.group(1) if m else None
        return out

    def release_by_id(self, repo, release_id):
        return self.get("/repos/%s/releases/%s" % (repo, release_id), missing_ok=True)

    def update_release(self, repo, release_id, payload):
        return self.json("PATCH", self.api + "/repos/%s/releases/%s" % (repo, release_id), payload)

    def create_release(self, repo, payload):
        return self.json("POST", self.api + "/repos/%s/releases" % repo, payload)

    def delete_asset(self, repo, asset_id):
        status, _, body = self.request("DELETE", self.api + "/repos/%s/releases/assets/%s" % (repo, asset_id))
        if status == 404:
            return
        if not (200 <= status < 300):
            if status >= 500 or status == 429:
                raise TransientFailure("GitHub API HTTP %s deleting asset %s" % (status, asset_id))
            raise HttpError(status, body, self.api)

    def delete_release(self, repo, release_id):
        url = self.api + "/repos/%s/releases/%s" % (repo, release_id)
        status, _, body = self.request("DELETE", url)
        if status == 404:
            return
        if not (200 <= status < 300):
            if status >= 500 or status == 429:
                raise TransientFailure("GitHub API HTTP %s deleting release %s" % (status, release_id))
            raise HttpError(status, body, url)

    def delete_tag(self, repo, tag):
        url = self.api + "/repos/%s/git/refs/tags/%s" % (repo, urllib.parse.quote(tag, safe=""))
        status, _, body = self.request("DELETE", url)
        if status == 404:
            return
        if status == 422 and b"does not exist" in (body or b"").lower():
            return
        if not (200 <= status < 300):
            if status >= 500 or status == 429:
                raise TransientFailure("GitHub API HTTP %s deleting tag %s" % (status, tag))
            raise HttpError(status, body, url)

    def download_asset(self, asset):
        url = asset.get("url")
        if not url:
            raise PauseRequired("release asset has no API url")
        data = None
        last = None
        headers = {
            "Accept": "application/octet-stream",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "D3RPC-updater",
        }
        if self.token:
            headers["Authorization"] = "Bearer " + self.token
        for attempt in range(4):
            try:
                req = urllib.request.Request(url, headers=headers)
                with urllib.request.urlopen(req, timeout=120) as resp:
                    data = resp.read()
                break
            except urllib.error.HTTPError as e:
                last = "HTTP %s" % e.code
                if e.code in (429, 500, 502, 503, 504) and attempt < 3:
                    time.sleep(2 ** attempt)
                    continue
                raise PauseRequired("cannot download release asset %s: %s" % (asset.get("name"), last))
            except (urllib.error.URLError, TimeoutError, OSError) as e:
                last = e
                if attempt < 3:
                    time.sleep(2 ** attempt)
                    continue
                raise TransientFailure("network error downloading %s: %s" % (asset.get("name"), e))
        return data

    def upload_asset(self, repo, release_id, name, path):
        url = self.uploads + "/repos/%s/releases/%s/assets?name=%s" % (
            repo, release_id, urllib.parse.quote(name))
        data = path.read_bytes()
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "D3RPC-updater",
            "Content-Type": "application/octet-stream",
        }
        if self.token:
            headers["Authorization"] = "Bearer " + self.token
        last = None
        for attempt in range(4):
            try:
                status, _, body = self.request("POST", url, data=data, headers=headers,
                                               timeout=180, retries=1)
            except TransientFailure as e:
                last = e
                if attempt < 3:
                    time.sleep(2 ** attempt)
                    continue
                raise
            if 200 <= status < 300:
                return json.loads(body.decode("utf-8"))
            if status == 422 and attempt < 3:
                fresh = self.release_by_id(repo, release_id)
                if fresh:
                    for asset in fresh.get("assets", []):
                        if asset.get("name") == name:
                            self.delete_asset(repo, asset["id"])
                last = "HTTP 422: " + body[:200].decode("utf-8", "replace")
                time.sleep(2 ** attempt)
                continue
            if (status >= 500 or status == 429) and attempt < 3:
                last = "HTTP %s" % status
                time.sleep(2 ** attempt)
                continue
            if status >= 500 or status == 429:
                raise TransientFailure("uploading %s failed: HTTP %s" % (name, status))
            raise HttpError(status, body, url)
        raise TransientFailure("uploading %s failed: %s" % (name, last))

def git(args, cwd, capture=True, check=True, env=None, retries=0, label=None):
    cmd = ["git"] + [str(a) for a in args]
    full_env = os.environ.copy()
    full_env.update(GIT_ENV)
    full_env["GIT_TERMINAL_PROMPT"] = "0"
    if env:
        full_env.update(env)
    last = None
    for attempt in range(max(1, retries + 1)):
        try:
            if capture:
                r = subprocess.run(cmd, cwd=str(cwd), env=full_env, text=True,
                                   capture_output=True)
                if r.returncode == 0:
                    return r.stdout.rstrip("\n")
                last = (r.stdout + r.stderr).strip()
            else:
                r = subprocess.run(cmd, cwd=str(cwd), env=full_env)
                if r.returncode == 0:
                    return ""
                last = "exit %d" % r.returncode
            if attempt < retries:
                time.sleep(2 ** attempt)
                continue
            if check:
                name = label or " ".join(cmd)
                raise TransientFailure("%s failed: %s" % (name, last[-800:]))
            return None
        except OSError as e:
            last = e
            if attempt < retries:
                time.sleep(2 ** attempt)
                continue
            if check:
                raise TransientFailure("cannot run git: %s" % e)
            return None
    return None

def run_step(cmd, cwd, env=None):
    print("+ " + " ".join(str(c) for c in cmd), flush=True)
    r = subprocess.run([str(c) for c in cmd], cwd=str(cwd), env=env)
    if r.returncode != 0:
        name = " ".join(str(c) for c in cmd)
        raise TestFailure("check failed: %s" % name)

def upstream_commit_for_tag(gh, upstream, tag):
    ref = gh.get("/repos/%s/git/ref/tags/%s" % (upstream, urllib.parse.quote(tag, safe="")),
                 missing_ok=True)
    if not ref:
        raise PauseRequired("NSD3Recomp tag %s no longer exists" % tag)
    obj = ref.get("object") or {}
    for _ in range(5):
        if obj.get("type") == "commit":
            return obj.get("sha")
        if obj.get("type") != "tag":
            raise PauseRequired("NSD3Recomp tag %s points to %s, not a commit"
                                % (tag, obj.get("type")))
        tag_obj = gh.get("/repos/%s/git/tags/%s" % (upstream, obj.get("sha")), missing_ok=True)
        if not tag_obj:
            raise PauseRequired("NSD3Recomp tag object for %s is missing" % tag)
        obj = tag_obj.get("object") or {}
    raise PauseRequired("NSD3Recomp tag %s has too many tag layers" % tag)

def clone_pinned(repo, tag, commit, dest, label):
    dest = pathlib.Path(dest)
    if dest.exists():
        shutil.rmtree(dest)
    url = "https://github.com/%s.git" % repo
    print("Cloning %s at %s (%s)" % (label, tag, commit), flush=True)
    git(["clone", "--quiet", "--depth", "1", "--branch", tag, "--single-branch", url, str(dest)],
        cwd=dest.parent, capture=True, retries=3, label="clone %s" % label)
    head = git(["rev-parse", "HEAD"], cwd=dest, capture=True)
    if head != commit:
        raise PauseRequired("%s tag %s moved: expected %s, got %s" % (label, tag, commit, head))
    return dest

def decomp_commit_at(gh, decomp, when):
    until = urllib.parse.quote(when.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
    commits = gh.get("/repos/%s/commits?sha=dev&until=%s&per_page=1" % (decomp, until),
                     missing_ok=True)
    if not commits:
        raise PauseRequired("cannot find a decomp source dev commit at %s" % until)
    return commits[0]["sha"]

def clone_commit(repo, commit, dest, label):
    dest = pathlib.Path(dest)
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True, exist_ok=True)
    url = "https://github.com/%s.git" % repo
    print("Cloning %s at %s" % (label, commit[:12]), flush=True)
    git(["init", "--quiet"], cwd=dest, capture=True)
    git(["remote", "add", "origin", url], cwd=dest, capture=True)
    git(["fetch", "--quiet", "--depth", "1", "origin", commit], cwd=dest, capture=True,
        retries=3, label="fetch %s" % label)
    git(["checkout", "--quiet", "--detach", "FETCH_HEAD"], cwd=dest, capture=True)
    head = git(["rev-parse", "HEAD"], cwd=dest, capture=True)
    if head != commit:
        raise PauseRequired("%s checkout mismatch: expected %s, got %s" % (label, commit, head))
    if not (dest / "src" / "X").is_dir():
        raise PauseRequired("%s has no src/X: %s" % (label, dest))
    return dest

def find_release_by_tag(releases, tag):
    matches = [r for r in releases if r.get("tag_name") == tag]
    if not matches:
        return None
    published = [r for r in matches if not r.get("draft")]
    drafts = [r for r in matches if r.get("draft")]
    if published and drafts:
        raise PauseRequired("both a draft and a published release exist for %s" % tag)
    if len(matches) > 1:
        raise PauseRequired("more than one release exists for %s" % tag)
    return matches[0]

def verify_remote_release(gh, release, local_info=None, expected_title=None, expected_body=None,
                          expected_tag=None):
    problems = []
    if expected_tag is not None and release.get("tag_name") != expected_tag:
        problems.append("tag is %r, expected %r" % (release.get("tag_name"), expected_tag))
    if expected_title is not None and release.get("name") != expected_title:
        problems.append("title is %r, expected %r" % (release.get("name"), expected_title))
    if expected_body is not None and (release.get("body") or "") != expected_body:
        problems.append("release notes do not match the generated notes")
    assets = release.get("assets") or []
    by_name = {}
    for asset in assets:
        name = asset.get("name")
        if not name:
            problems.append("release has an asset with no name")
            continue
        if name in by_name:
            problems.append("duplicate asset name: %s" % name)
        by_name[name] = asset
    if local_info is not None:
        if sorted(by_name) != sorted(local_info):
            problems.append("asset names are %s, expected %s"
                            % (sorted(by_name), sorted(local_info)))
        for name, info in local_info.items():
            asset = by_name.get(name)
            if not asset:
                continue
            if asset.get("size") != info["size"]:
                problems.append("%s size is %s, expected %s"
                                % (name, asset.get("size"), info["size"]))
            data = gh.download_asset(asset)
            got = hashlib.sha256(data).hexdigest()
            if got != info["sha"]:
                problems.append("%s sha256 is %s, expected %s" % (name, got, info["sha"]))
    else:
        names = sorted(by_name)
        if names != sorted(EXPECTED_ASSETS):
            problems.append("asset names are %s, expected %s"
                            % (names, sorted(EXPECTED_ASSETS)))
        sums_asset = by_name.get("SHA256SUMS.txt")
        if not sums_asset:
            problems.append("SHA256SUMS.txt is missing")
            return problems
        sums_text = gh.download_asset(sums_asset).decode("utf-8", "replace")
        sums = parse_sha256sums(sums_text)
        for name in EXPECTED_ASSETS:
            if name == "SHA256SUMS.txt":
                continue
            if name not in sums:
                problems.append("SHA256SUMS.txt has no line for %s" % name)
                continue
            asset = by_name.get(name)
            if not asset:
                continue
            data = gh.download_asset(asset)
            got = hashlib.sha256(data).hexdigest()
            if got != sums[name]:
                problems.append("%s sha256 does not match SHA256SUMS.txt" % name)
    return problems

def is_release_complete(gh, release, version):
    if not title_matches(release, version):
        return False, "title is not recognized for this version/upstream tag"
    if is_hidden_release(release):
        return False, "release is marked hidden"
    problems = verify_remote_release(gh, release)
    return not problems, "; ".join(problems)

def pending_changes(repo, tag):
    if git(["rev-parse", "-q", "--verify", "refs/tags/" + tag], cwd=repo, capture=True,
           check=False) is None:
        git(["fetch", "--quiet", "--tags", "origin"], cwd=repo, capture=True, retries=3,
            check=False, label="fetch tags")
    if git(["rev-parse", "-q", "--verify", "refs/tags/" + tag], cwd=repo, capture=True,
           check=False) is None:
        raise PauseRequired("release tag %s is not in the git history" % tag)
    out = git(["diff", "--name-only", tag, "--"] + RELEASE_PATHS, cwd=repo, capture=True)
    names = [line.strip() for line in out.splitlines() if line.strip()]
    untracked = git(["ls-files", "--others", "--exclude-standard", "--"] + RELEASE_PATHS,
                    cwd=repo, capture=True, check=False) or ""
    for line in untracked.splitlines():
        if line.strip() and line.strip() not in names:
            names.append(line.strip())
    return names

def last_pull_time(repo, base, releases):
    out = git(["log", "--format=%H%x00%cI", "--", "VERSION"], cwd=repo, capture=True, check=False) or ""
    for line in out.splitlines():
        parts = line.split("\x00")
        if len(parts) != 2:
            continue
        sha, when = parts
        text = git(["show", "%s:VERSION" % sha], cwd=repo, capture=True, check=False)
        parsed = parse_version(text or "")
        if parsed and base_text(parsed[0]) == base and parsed[1] == 1:
            try:
                return parse_time(when)
            except ValueError:
                continue
    for r in releases:
        if r.get("tag_name") == "v%s-1" % base and not r.get("draft") and not r.get("prerelease"):
            if r.get("published_at"):
                try:
                    return parse_time(r["published_at"])
                except ValueError:
                    pass
    return None

def mod_changes_since(repo, previous_tag):
    if not previous_tag:
        return []
    out = git(["log", "--format=%s", "%s..HEAD" % previous_tag, "--"] + MOD_CHANGE_PATHS,
              cwd=repo, capture=True, check=False) or ""
    skip_prefixes = (
        "Sync with NSD3Recomp", "Release D3RPC", "Prepare D3RPC",
        "Pause auto updates",
    )
    subjects = []
    for line in out.splitlines():
        subject = line.strip()
        if not subject or subject.startswith(skip_prefixes):
            continue
        if subject not in subjects:
            subjects.append(subject)
    return subjects

def upstream_release_for_base(releases, base):
    matches = []
    for r in stable_releases(releases):
        parsed = parse_upstream_tag(r.get("tag_name", ""))
        if parsed and base_text(parsed) == base:
            matches.append(r)
    if not matches:
        raise PauseRequired(
            "no published stable NSD3Recomp release matches v%s" % base)
    matches.sort(key=r_time)
    return matches[-1]

def previous_published_release(releases, target_tag):
    published = [
        r for r in releases
        if not r.get("draft") and not r.get("prerelease") and r.get("published_at")
        and r.get("tag_name") != target_tag
    ]
    published.sort(key=r_time)
    return published[-1] if published else None

def is_version_tag(tag):
    if not isinstance(tag, str):
        return False
    return bool(parse_version(tag[1:] if tag.startswith("v") else tag))

def prune_old_releases(gh, repo, keep_tag):
    """Delete every D3RPC release and old version tag except keep_tag."""
    releases = gh.releases(repo)
    if keep_tag and not any(r.get("tag_name") == keep_tag for r in releases):
        raise PauseRequired("release %s is not in the release list; not pruning" % keep_tag)
    removed_releases = []
    for release in releases:
        tag = release.get("tag_name") or ""
        if tag == keep_tag:
            continue
        gh.delete_release(repo, release["id"])
        removed_releases.append(tag)
        if tag:
            print("Deleted old release %s." % tag, flush=True)
    removed_tags = []
    for item in gh.tags(repo):
        tag = item.get("name") if isinstance(item, dict) else ""
        if not tag or tag == keep_tag or not is_version_tag(tag):
            continue
        gh.delete_tag(repo, tag)
        removed_tags.append(tag)
        print("Deleted old tag %s." % tag, flush=True)
    return removed_releases, removed_tags

def hide_release(gh, repo, release_id, reason):
    release = gh.release_by_id(repo, release_id)
    if not release:
        raise TransientFailure("release %s no longer exists to hide" % release_id)
    name = release.get("name") or ""
    if not name.startswith(HIDDEN_PREFIX):
        name = HIDDEN_PREFIX + name
    body = release.get("body") or ""
    warning = "> **%s** %s\n\n" % (HIDDEN_MARK, " ".join(str(reason).split()))
    if not body.startswith("> **" + HIDDEN_MARK):
        body = warning + body
    gh.update_release(repo, release_id, {
        "draft": True,
        "name": name,
        "body": body,
        "prerelease": False,
    })
    print("Hidden release %s (%s) as a draft." % (release.get("tag_name"), release_id), flush=True)

def pause_commit_on_parent(repo, parent_sha, pause_path, message):
    blob = git(["hash-object", "-w", str(pause_path)], cwd=repo, capture=True)
    tmp_dir = os.environ.get("RUNNER_TEMP") or tempfile.gettempdir()
    fd, index_path = tempfile.mkstemp(prefix="d3rpc-pause-index-", dir=tmp_dir)
    os.close(fd)
    os.unlink(index_path)
    index_env = {"GIT_INDEX_FILE": index_path}
    try:
        git(["read-tree", parent_sha], cwd=repo, capture=True, env=index_env)
        git(["update-index", "--add", "--cacheinfo", "100644", blob, PAUSE_PATH],
            cwd=repo, capture=True, env=index_env)
        tree = git(["write-tree"], cwd=repo, capture=True, env=index_env)
        commit = git(["commit-tree", tree, "-p", parent_sha, "-m", message],
                     cwd=repo, capture=True, env=index_env)
    finally:
        try:
            os.unlink(index_path)
        except OSError:
            pass
    return commit

def push_pause_commit(repo, commit):
    git(["push", "--quiet", "origin", "%s:refs/heads/main" % commit], cwd=repo,
        capture=True, retries=2, label="push pause file")
    remote = git(["ls-remote", "origin", "refs/heads/main"], cwd=repo, capture=True,
                 retries=3, label="verify remote main")
    if not remote or remote.split()[0] != commit:
        raise TransientFailure("push did not update main with the pause commit")

def write_pause_file(repo, reason, run_url=""):
    path = pathlib.Path(repo) / PAUSE_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(pause_file_text(reason, run_url), encoding="utf-8")
    print("PAUSE: " + " ".join(str(reason).split()), flush=True)
    message = "Pause auto updates: " + " ".join(str(reason).split())[:80]
    try:
        git(["reset", "--quiet", "HEAD", "--", "."], cwd=repo, capture=True, check=False)
        git(["add", "--", PAUSE_PATH], cwd=repo, capture=True)
        staged = git(["diff", "--cached", "--name-only"], cwd=repo,
                     capture=True, check=False) or ""
        if staged.strip():
            names = [line.strip() for line in staged.splitlines() if line.strip()]
            if names != [PAUSE_PATH]:
                raise RuntimeError("unexpected staged files: %s" % ", ".join(names))
            git(["commit", "-m", message, "--", PAUSE_PATH], cwd=repo, capture=True,
                env=GIT_ENV)
            local_head = git(["rev-parse", "HEAD"], cwd=repo, capture=True)
        else:
            local_head = git(["rev-parse", "HEAD"], cwd=repo, capture=True)
        try:
            push_pause_commit(repo, local_head)
            print("Pause file committed and pushed.", flush=True)
            return True
        except TransientFailure:
            git(["fetch", "--quiet", "origin", "main"], cwd=repo, capture=True,
                retries=3, label="fetch latest main for pause file")
            remote_head = git(["rev-parse", "FETCH_HEAD"], cwd=repo, capture=True)
            commit = pause_commit_on_parent(repo, remote_head, path, message)
            push_pause_commit(repo, commit)
            print("Pause file committed on latest main and pushed.", flush=True)
            return True
    except Exception as e:
        print("Warning: could not save the pause file to the repository: %s" % e, flush=True)
        return False

def step_summary(text):
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        try:
            with open(path, "a", encoding="utf-8") as f:
                f.write(text.rstrip() + "\n")
        except OSError:
            pass

def run_tests(repo, upstream_dir, env, full=True):
    test_env = env.copy()
    test_env.update({
        "D3RPC_UPSTREAM": str(upstream_dir),
        "D3RPC_REQUIRE_UPSTREAM": "1",
        "D3RPC_REQUIRE_TOOLS": "1",
        "D3RPC_REQUIRE_ASSETS": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
    })
    steps = []
    if full:
        steps += [
            [sys.executable, "tests/sync_test.py"],
            [sys.executable, "tests/overlay_test.py"],
            [sys.executable, "tests/updater_test.py"],
            [sys.executable, "tests/updater_e2e_test.py"],
        ]
    steps += [
        ["./tests/run.sh", "./src/recomp"],
        ["./tests/sheet_send_test.sh", "./src/recomp"],
        ["./tests/host_session_test.sh", "./src/recomp"],
        ["./tests/doctor_test.sh"],
        ["./tests/socket_fail_test.sh"],
        ["./tests/tools_test.sh"],
        ["./tests/bot_test.sh"],
        ["./tests/wire_test.sh"],
        ["./tools/compile-check.sh"],
        ["./tests/package_test.sh"],
        ["./tests/install_test.sh"],
    ]
    for step in steps:
        run_step(step, repo, test_env)

def sync_drop(repo, upstream_dir, decomp_dir):
    cmd = [sys.executable, "tools/sync.py", "--tree", str(upstream_dir)]
    if decomp_dir:
        cmd += ["--decomp", str(decomp_dir)]
    run_step(cmd, repo)
    check = [sys.executable, "tools/sync.py", "--tree", str(upstream_dir)]
    if decomp_dir:
        check += ["--decomp", str(decomp_dir)]
    check += ["--check"]
    run_step(check, repo)

def build_artifacts(repo, dist_dir, env):
    test_env = env.copy()
    test_env.update({
        "D3RPC_REQUIRE_ASSETS": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
    })
    if dist_dir.exists():
        shutil.rmtree(dist_dir)
    run_step(["./tools/package.sh", str(dist_dir)], repo, test_env)
    info = {}
    for name in EXPECTED_ASSETS:
        path = dist_dir / name
        if not path.is_file():
            raise PauseRequired("packaging did not make %s" % name)
        info[name] = {"path": path, "size": path.stat().st_size, "sha": sha256_file(path)}
    return info

def verify_upstream_pin(gh, upstream, release):
    rid = release.get("id")
    tag = release.get("tag_name")
    fresh = gh.release_by_id(upstream, rid)
    if not fresh:
        raise PauseRequired("NSD3Recomp release %s disappeared while building" % tag)
    if fresh.get("draft") or fresh.get("prerelease") or fresh.get("tag_name") != tag:
        raise PauseRequired("NSD3Recomp release %s changed while building" % tag)
    expected_commit = upstream_commit_for_tag(gh, upstream, tag)
    return expected_commit

def current_run_url():
    server = os.environ.get("GITHUB_SERVER_URL", "")
    run_id = os.environ.get("GITHUB_RUN_ID", "")
    if server and run_id:
        return "%s/%s/actions/runs/%s" % (server, os.environ.get("GITHUB_REPOSITORY", ""), run_id)
    return ""

def is_allowed_commit_path(rel):
    return (rel in {"VERSION", "PATCHES.json"} or rel.startswith("src/recomp/")
            or rel.startswith("src/windows/") or rel.startswith("blocks/"))

VERSION_HEADER = "src/recomp/src/mods/d3rpc_version.h"

def version_header_text(version):
    return ('// Generated by tools/sync.py from VERSION. Do not edit.\n'
            '#pragma once\n'
            '#define D3RPC_VERSION "%s"\n' % version)

def set_version(repo, version):
    """Write VERSION, the in-game version header and PATCHES.json."""
    repo_path = pathlib.Path(repo)
    manifest_path = repo_path / "PATCHES.json"
    manifest = None
    if manifest_path.is_file():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except ValueError as e:
            raise PauseRequired("PATCHES.json is not valid JSON: %s" % e)
        if not isinstance(manifest, dict):
            raise PauseRequired("PATCHES.json must hold a JSON object")
    header_path = repo_path / VERSION_HEADER
    header_text = None
    header_entry = None
    if header_path.parent.is_dir():
        header_text = version_header_text(version)
        if manifest is not None:
            adds = manifest.get("add")
            if isinstance(adds, list):
                for item in adds:
                    if isinstance(item, dict) and item.get("path") == VERSION_HEADER:
                        header_entry = item
                        break
            if header_entry is None:
                raise PauseRequired("PATCHES.json has no add entry for %s" % VERSION_HEADER)
    (repo_path / "VERSION").write_text(version + "\n", encoding="utf-8")
    changed = False
    if header_text is not None:
        header_path.write_text(header_text, encoding="utf-8")
        if header_entry is not None:
            header_entry["sha256"] = hashlib.sha256(header_text.encode("utf-8")).hexdigest()
            changed = True
    if manifest is not None:
        if manifest.get("release") != version:
            manifest["release"] = version
            changed = True
        if changed:
            manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

def commit_and_push(repo, start_sha, target_version, message):
    status = git(["status", "--porcelain", "--untracked-files=all"], cwd=repo,
                 capture=True) or ""
    outside = []
    for line in status.splitlines():
        if not line.strip():
            continue
        rel = line[3:].strip()
        if " -> " in rel:
            rel = rel.split(" -> ")[-1].strip()
        if rel.startswith('"') and rel.endswith('"'):
            rel = rel[1:-1]
        if rel and not is_allowed_commit_path(rel):
            outside.append(rel)
    if outside:
        raise PauseRequired("unexpected files changed before commit: %s" % ", ".join(outside[:10]))
    set_version(repo, target_version)
    paths = ["VERSION", "PATCHES.json", "blocks", "src/recomp", "src/windows"]
    git(["add", "-A", "--"] + paths, cwd=repo, capture=True)
    staged = git(["diff", "--cached", "--name-only"], cwd=repo, capture=True, check=False) or ""
    if staged.strip():
        git(["commit", "-m", message, "--"] + paths, cwd=repo, capture=True, env=GIT_ENV)
        head = git(["rev-parse", "HEAD"], cwd=repo, capture=True)
    else:
        head = start_sha
    remote = git(["ls-remote", "origin", "refs/heads/main"], cwd=repo, capture=True,
                 retries=3, label="read remote main")
    remote_sha = remote.split()[0] if remote else ""
    if remote_sha != start_sha:
        raise TransientFailure(
            "main moved while the update was being checked (started %s, now %s)"
            % (start_sha[:12], remote_sha[:12]))
    if head != start_sha:
        git(["push", "--quiet", "origin", "HEAD:main"], cwd=repo, capture=True, retries=2,
            label="push main")
        pushed = git(["ls-remote", "origin", "refs/heads/main"], cwd=repo, capture=True, retries=3,
                     label="verify remote main").split()[0]
        if pushed != head:
            raise TransientFailure("push did not update main to %s" % head[:12])
    return head

def resolve_remote_tag(repo, tag):
    out = git(["ls-remote", "--tags", "origin", "refs/tags/" + tag, "refs/tags/" + tag + "^{}"],
              cwd=repo, capture=True, retries=3, label="read remote tag " + tag) or ""
    direct = None
    peeled = None
    for line in out.splitlines():
        parts = line.split()
        if len(parts) < 2:
            continue
        sha, ref = parts[0], parts[1]
        if ref == "refs/tags/" + tag:
            direct = sha
        elif ref == "refs/tags/" + tag + "^{}":
            peeled = sha
    return peeled or direct

def push_tag(repo, tag, head):
    existing = resolve_remote_tag(repo, tag)
    if existing:
        if existing != head:
            raise PauseRequired("tag %s already exists at %s, not at the tested commit %s"
                                % (tag, existing[:12], head[:12]))
        print("Tag %s already points at %s." % (tag, head[:12]), flush=True)
        return
    git(["tag", "-f", tag, head], cwd=repo, capture=True)
    try:
        git(["push", "--quiet", "origin", "refs/tags/" + tag], cwd=repo, capture=True,
            retries=1, label="push tag " + tag)
    except TransientFailure:
        existing = resolve_remote_tag(repo, tag)
        if existing == head:
            return
        if existing:
            raise PauseRequired("tag %s exists at %s, not at the tested commit %s"
                                % (tag, existing[:12], head[:12]))
        raise
    if resolve_remote_tag(repo, tag) != head:
        raise TransientFailure("tag %s is not at the tested commit after push" % tag)

def publish_release(gh, repo, upstream, up_release, up_commit, target_tag, head,
                    title, body, local_info):
    existing = find_release_by_tag(gh.releases(repo), target_tag)
    draft = existing
    if draft:
        if not draft.get("draft"):
            raise PauseRequired("a published release already exists for %s" % target_tag)
        if is_hidden_release(draft):
            raise PauseRequired("draft release %s is marked hidden; review it before publishing"
                                % target_tag)
        draft = gh.update_release(repo, draft["id"], {
            "name": title, "body": body, "draft": True, "prerelease": False,
        })
    else:
        draft = gh.create_release(repo, {
            "tag_name": target_tag,
            "target_commitish": head,
            "name": title,
            "body": body,
            "draft": True,
            "prerelease": False,
        })
    rid = draft["id"]
    for asset in (gh.release_by_id(repo, rid) or {}).get("assets", []):
        gh.delete_asset(repo, asset["id"])
    for name in EXPECTED_ASSETS:
        info = local_info[name]
        gh.upload_asset(repo, rid, name, info["path"])
        print("Uploaded %s to draft release %s." % (name, target_tag), flush=True)

    draft = gh.release_by_id(repo, rid)
    if not draft:
        raise PauseRequired("draft release %s disappeared before verification" % target_tag)
    problems = verify_remote_release(gh, draft, local_info=local_info,
                                     expected_title=title, expected_body=body,
                                     expected_tag=target_tag)
    if not draft.get("draft"):
        problems.append("release is not a draft before publish")
    if problems:
        raise PauseRequired("draft release %s failed verification: %s"
                            % (target_tag, "; ".join(problems)), hide_release_id=rid)

    if verify_upstream_pin(gh, upstream, up_release) != up_commit:
        raise PauseRequired("NSD3Recomp release changed before publishing %s" % target_tag,
                            hide_release_id=rid)

    try:
        published = gh.update_release(repo, rid, {
            "draft": False,
            "prerelease": False,
            "make_latest": "true",
        })
        print("Published release %s: %s" % (target_tag, published.get("html_url")), flush=True)
    except Exception as e:
        try:
            fresh = gh.release_by_id(repo, rid)
        except Exception:
            fresh = None
        if fresh is not None and fresh.get("draft"):
            if isinstance(e, HttpError):
                raise PauseRequired("publishing draft %s failed: %s" % (target_tag, e),
                                    hide_release_id=rid)
            raise TransientFailure(
                "publish request failed; release %s is still a hidden draft: %s"
                % (target_tag, e))
        if fresh is None:
            raise PauseRequired(
                "publish request for %s failed and its state is unknown: %s"
                % (target_tag, e), hide_release_id=rid)
        problems = verify_remote_release(gh, fresh, local_info=local_info,
                                         expected_title=title, expected_body=body,
                                         expected_tag=target_tag)
        if problems:
            raise PauseRequired("published release %s failed verification: %s"
                                % (target_tag, "; ".join(problems)), hide_release_id=rid)
        return fresh
    problems = []
    try:
        final = gh.release_by_id(repo, rid)
        if not final or final.get("draft"):
            problems.append("release is still a draft after publishing")
        else:
            problems += verify_remote_release(gh, final, local_info=local_info,
                                              expected_title=title, expected_body=body,
                                              expected_tag=target_tag)
    except Exception as e:
        problems.append("post-publish verification could not run: %s" % e)
    if problems:
        raise PauseRequired("published release %s failed verification: %s"
                            % (target_tag, "; ".join(problems)), hide_release_id=rid)
    return final

def cmd_run(args, gh, repo, upstream, decomp, repo_path, now, run_url):
    pause_path = repo_path / PAUSE_PATH
    if pause_path.exists():
        text = pause_path.read_text(encoding="utf-8", errors="replace").strip()
        reason = " ".join(text.splitlines()[:4])
        event = os.environ.get("GITHUB_EVENT_NAME")
        if event in ("schedule", "push"):
            label = "scheduled" if event == "schedule" else "push"
            print("Auto updates are paused; skipped this %s run.\n" % label + reason, flush=True)
            step_summary("Auto updates are paused; skipped this %s run.\n\n```\n%s\n```" % (label, reason))
            return 0
        raise TransientFailure("Auto updates are paused; fix the cause and delete %s\n%s"
                               % (PAUSE_PATH, reason))

    if not gh.token:
        raise TransientFailure("GITHUB_TOKEN or GH_TOKEN is not set")

    current_raw = (repo_path / "VERSION").read_text(encoding="utf-8").strip()
    parsed = parse_version(current_raw)
    if not parsed:
        raise PauseRequired("VERSION is not in X.Y.Z-N form: %r" % current_raw)
    cur_base, cur_rev = parsed
    cur_base_str = base_text(cur_base)

    start_sha = git(["rev-parse", "HEAD"], cwd=repo_path, capture=True)
    our_releases = gh.releases(repo)
    upstream_releases = gh.releases(upstream)
    newest, previous = choose_upstream(upstream_releases)

    current_tag = "v" + current_raw
    cur_release = find_release_by_tag(our_releases, current_tag)

    pending = pending_changes(repo_path, current_tag) if cur_release else []
    last_pull = last_pull_time(repo_path, cur_base_str, our_releases)
    action = choose_action(current_raw, upstream_releases, args.force, now, last_pull, pending)

    if cur_release and not cur_release.get("draft"):
        ok, why = is_release_complete(gh, cur_release, current_raw)
        if not ok:
            raise PauseRequired("release %s failed verification: %s" % (current_tag, why),
                                hide_release_id=cur_release["id"])
        if action["action"] == "none":
            prune_old_releases(gh, repo, current_tag)
            print(action["reason"], flush=True)
            step_summary("D3RPC %s: %s" % (current_raw, action["reason"]))
            return 0
    elif cur_release and cur_release.get("draft"):
        if is_hidden_release(cur_release):
            raise PauseRequired("draft release %s is marked hidden; review it before any update"
                                % current_tag)
        if action["action"] == "none":
            action = {
                "action": "build",
                "mode": "repair",
                "target_version": current_raw,
                "upstream_release": newest,
                "previous_release": previous,
                "reason": "finishing the unpublished draft for %s" % current_tag,
            }
    elif not cur_release:
        if action["action"] == "none" and parse_upstream_tag(newest["tag_name"]) == tuple(
                int(x) for x in cur_base_str.split(".")):
            action = {
                "action": "build",
                "mode": "repair",
                "target_version": current_raw,
                "upstream_release": newest,
                "previous_release": previous,
                "reason": "release %s is missing" % current_tag,
            }
        elif action["action"] == "none":
            print(action["reason"], flush=True)
            step_summary("D3RPC %s has no release yet; %s" % (current_raw, action["reason"]))
            return 0

    if action["action"] != "build":
        print(action["reason"], flush=True)
        step_summary("D3RPC %s: %s" % (current_raw, action["reason"]))
        return 0

    mode = action["mode"]
    target_version = action["target_version"]
    target_tag = "v" + target_version
    target_parsed = parse_version(target_version)
    if not target_parsed:
        raise PauseRequired("target version is not in X.Y.Z-N form: %r" % target_version)
    target_base = base_text(target_parsed[0])
    up_release = upstream_release_for_base(upstream_releases, target_base)
    up_tag = up_release.get("tag_name")

    existing_target = find_release_by_tag(our_releases, target_tag)
    if existing_target:
        if not existing_target.get("draft"):
            raise PauseRequired("a published release already exists for %s" % target_tag)
        if is_hidden_release(existing_target):
            raise PauseRequired("draft release %s is marked hidden; review it before publishing"
                                % target_tag)
    print("Plan: %s -> %s (%s)" % (action["reason"], target_version, mode), flush=True)

    up_commit = upstream_commit_for_tag(gh, upstream, up_tag)
    prev_tag = None
    prev_commit = None
    if mode == "upstream" and action.get("previous_release"):
        prev_release = action["previous_release"]
        if prev_release.get("tag_name") != up_tag:
            prev_tag = prev_release["tag_name"]
            prev_commit = upstream_commit_for_tag(gh, upstream, prev_tag)

    base = pathlib.Path(os.environ.get("RUNNER_TEMP") or tempfile.gettempdir())
    work = pathlib.Path(tempfile.mkdtemp(prefix="d3rpc-updater-", dir=str(base)))
    try:
        up_dir = clone_pinned(upstream, up_tag, up_commit, work / "upstream-new", "NSD3Recomp")
        decomp_when = r_time(up_release)
        decomp_sha = decomp_commit_at(gh, decomp, decomp_when)
        decomp_dir = clone_commit(decomp, decomp_sha, work / "decomp", "decomp")
        test_env = os.environ.copy()
        test_env["PYTHONDONTWRITEBYTECODE"] = "1"

        if prev_tag:
            prev_dir = clone_pinned(upstream, prev_tag, prev_commit,
                                    work / "upstream-previous", "NSD3Recomp")
            print("Checking the drop against previous NSD3Recomp %s ..." % prev_tag, flush=True)
            sync_drop(repo_path, prev_dir, decomp_dir)
            run_tests(repo_path, prev_dir, test_env, full=False)

        print("Syncing the drop with NSD3Recomp %s ..." % up_tag, flush=True)
        sync_drop(repo_path, up_dir, decomp_dir)
        run_tests(repo_path, up_dir, test_env, full=True)

        if verify_upstream_pin(gh, upstream, up_release) != up_commit:
            raise PauseRequired("NSD3Recomp release %s changed while it was being tested" % up_tag)

        version_path = repo_path / "VERSION"
        manifest_path = repo_path / "PATCHES.json"
        header_path = repo_path / VERSION_HEADER
        old_version_text = version_path.read_text(encoding="utf-8")
        old_manifest_text = manifest_path.read_text(encoding="utf-8") if manifest_path.is_file() else None
        old_header_text = header_path.read_text(encoding="utf-8") if header_path.is_file() else None
        set_version(repo_path, target_version)
        try:
            dist_dir = work / "dist"
            local_info = build_artifacts(repo_path, dist_dir, test_env)
        except Exception:
            version_path.write_text(old_version_text, encoding="utf-8")
            if old_manifest_text is not None:
                manifest_path.write_text(old_manifest_text, encoding="utf-8")
            if old_header_text is not None:
                header_path.write_text(old_header_text, encoding="utf-8")
            raise

        version_path.write_text(old_version_text, encoding="utf-8")
        if old_manifest_text is not None:
            manifest_path.write_text(old_manifest_text, encoding="utf-8")
        if old_header_text is not None:
            header_path.write_text(old_header_text, encoding="utf-8")

        prev_our = previous_published_release(our_releases, target_tag)
        prev_our_tag = prev_our.get("tag_name") if prev_our else None
        mod_changes = mod_changes_since(repo_path, prev_our_tag) if prev_our_tag else []
        title = release_title(up_tag)
        body = release_notes(target_version, up_tag, mode, mod_changes)

        if verify_upstream_pin(gh, upstream, up_release) != up_commit:
            raise PauseRequired("NSD3Recomp release %s changed before commit" % up_tag)

        if mode == "upstream":
            message = "Sync with NSD3Recomp %s" % up_tag
        elif mode == "mod":
            message = "Release D3RPC %s for NSD3Recomp %s" % (target_version, up_tag)
        elif mode == "repair":
            message = "Prepare D3RPC %s release files for NSD3Recomp %s" % (target_version, up_tag)
        else:
            message = "Release D3RPC %s for NSD3Recomp %s" % (target_version, up_tag)

        existing_tag_commit = resolve_remote_tag(repo_path, target_tag)
        if existing_tag_commit:
            drop_status = git(["status", "--porcelain", "--", "PATCHES.json", "blocks", "src/recomp", "src/windows"],
                              cwd=repo_path, capture=True) or ""
            needs_commit = target_version != current_raw or bool(drop_status.strip())
            if needs_commit or existing_tag_commit != start_sha:
                raise PauseRequired(
                    "tag %s already exists at %s, not at the tested commit %s"
                    % (target_tag, existing_tag_commit[:12], start_sha[:12]))

        head = commit_and_push(repo_path, start_sha, target_version, message)
        push_tag(repo_path, target_tag, head)

        if verify_upstream_pin(gh, upstream, up_release) != up_commit:
            raise PauseRequired("NSD3Recomp release %s changed before publishing" % up_tag)

        final = publish_release(gh, repo, upstream, up_release, up_commit, target_tag, head,
                                title, body, local_info)
        print("Release %s is live: %s" % (target_tag, final.get("html_url")), flush=True)
        prune_old_releases(gh, repo, target_tag)
        step_summary(
            "Published [%s](%s) for NSD3Recomp %s.\n\n%s"
            % (title, final.get("html_url"), up_tag, body))
        return 0
    finally:
        shutil.rmtree(work, ignore_errors=True)

def cmd_hide(args, gh, repo, repo_path, run_url):
    tag = args.hide_tag.strip()
    if not tag.startswith("v"):
        tag = "v" + tag
    if not gh.token:
        raise TransientFailure("GITHUB_TOKEN or GH_TOKEN is not set")
    releases = gh.releases(repo)
    release = find_release_by_tag(releases, tag)
    if not release:
        raise TransientFailure("no release found for tag %s" % tag)
    reason = args.hide_reason.strip() or "Hidden by manual request."
    hide_release(gh, repo, release["id"], reason)
    if not write_pause_file(repo_path, "release %s was hidden by hand: %s" % (tag, reason),
                            run_url):
        raise TransientFailure("release %s was hidden, but the pause file could not be pushed"
                               % tag)
    step_summary("Hidden release %s and paused auto updates: %s" % (tag, reason))
    return 0

def main(argv=None):
    ap = argparse.ArgumentParser(description="Follow NSD3Recomp and publish D3RPC safely.")
    ap.add_argument("--force", action="store_true",
                    help="publish even without a change, bypassing the waits")
    ap.add_argument("--hide-tag", default="",
                    help="hide (unpublish) this release as bad and pause auto updates")
    ap.add_argument("--hide-reason", default="", help="reason for --hide-tag")
    ap.add_argument("--now", default="", help="override the current time (ISO 8601, for tests)")
    ap.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY") or DEFAULT_REPO)
    ap.add_argument("--upstream", default=DEFAULT_UPSTREAM)
    ap.add_argument("--decomp", default=DEFAULT_DECOMP)
    args = ap.parse_args(argv)

    now = parse_time(args.now) if args.now else utcnow()
    repo_path = pathlib.Path.cwd()
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    gh = GitHub(token)
    repo = args.repo
    run_url = current_run_url()

    try:
        if args.hide_tag:
            return cmd_hide(args, gh, repo, repo_path, run_url)
        return cmd_run(args, gh, repo, args.upstream, args.decomp, repo_path, now, run_url)
    except PauseRequired as e:
        if e.hide_release_id:
            try:
                hide_release(gh, repo, e.hide_release_id, e.reason)
            except Exception as hide_error:
                print("Warning: could not hide release %s: %s"
                      % (e.hide_release_id, hide_error), flush=True)
        write_pause_file(repo_path, e.reason, run_url)
        print("FAILED: " + str(e), flush=True)
        step_summary("Update stopped and paused:\n\n```\n%s\n```" % e)
        return 1
    except TransientFailure as e:
        print("FAILED (not paused): " + str(e), flush=True)
        step_summary("Update failed without pausing:\n\n```\n%s\n```" % e)
        return 1
    except HttpError as e:
        print("FAILED (not paused): GitHub API: %s" % e, flush=True)
        step_summary("Update failed without pausing:\n\n```\n%s\n```" % e)
        return 1

if __name__ == "__main__":
    sys.exit(main())
