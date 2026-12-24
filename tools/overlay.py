#!/usr/bin/env python3
"""Apply or remove the D3RPC add-only source overlay safely.

The manifest (PATCHES.json) lists new files, marked blocks in shared files,
anchors for new blocks, and settings keys.  Every check runs before any file
is changed.  Writes use a temporary file in the same folder and rename.
"""
import argparse
import hashlib
import json
import os
import pathlib
import re
import shutil
import sys
import tempfile

sys.dont_write_bytecode = True
HERE = pathlib.Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import d3_data

STATE_FORMAT = 1
STATE_DIR = "d3rpc-installer"
STATE_NAME = "state.json"
LEGACY_STATE = "state"
BACKUP_DIR = "backup"
HEX_RE = re.compile(r"^[0-9a-f]{64}$")


class OverlayError(Exception):
    pass


class Conflict(OverlayError):
    pass


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def text_bytes(data):
    """True when the bytes look like text, not a binary file."""
    return b"\0" not in data


def normalize(data):
    """CRLF becomes LF for text files; binary files keep exact bytes."""
    if text_bytes(data):
        return data.replace(b"\r\n", b"\n")
    return data


def file_hash(data):
    return sha256(normalize(data))


def safe_rel(rel, what="path"):
    if not isinstance(rel, str) or not rel:
        raise OverlayError("%s must be a non-empty string" % what)
    if rel.startswith("/") or rel.startswith("\\") or re.match(r"^[A-Za-z]:", rel):
        raise OverlayError("%s is not relative: %s" % (what, rel))
    if "\\" in rel:
        raise OverlayError("%s uses a backslash: %s" % (what, rel))
    parts = rel.split("/")
    if any(p in ("", ".", "..") for p in parts):
        raise OverlayError("%s is not a safe relative path: %s" % (what, rel))
    return rel


def inside(path, root):
    try:
        path.resolve().relative_to(root)
        return True
    except ValueError:
        return False


def check_inside(path, root, what):
    if not inside(path, root):
        raise OverlayError("%s points outside its folder: %s" % (what, path))


def atomic_write(path, data, mode=None):
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix=".d3rpc-tmp-", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        if mode is not None:
            os.chmod(temp, mode)
        os.replace(temp, path)
    except BaseException:
        try:
            os.unlink(temp)
        except OSError:
            pass
        raise


def read_bytes(path):
    return pathlib.Path(path).read_bytes()


def split_lines(text):
    """Return (lines, newline, had_final_newline)."""
    newline = "\r\n" if "\r\n" in text else "\n"
    lf = text.replace("\r\n", "\n")
    final = lf.endswith("\n")
    lines = lf.split("\n")
    if final:
        lines = lines[:-1]
    return lines, newline, final


def join_lines(lines, newline, final):
    text = "\n".join(lines)
    if final and lines:
        text += "\n"
    elif final and not lines:
        text = ""
    return text.replace("\n", newline)


def read_text_file(path):
    raw = read_bytes(path)
    text = raw.decode("utf-8", "surrogateescape").replace("\r\n", "\n")
    return raw, text


def encode_text(text, newline):
    return text.replace("\n", newline).encode("utf-8", "surrogateescape")


def line_list(value, what):
    if value is None:
        return []
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list) or not all(isinstance(x, str) for x in value):
        raise OverlayError("%s must be a list of strings" % what)
    return [x.replace("\r\n", "\n").replace("\r", "\n") for x in value]


def find_anchor(lines, anchor):
    """Return the one line index where anchor matches, or raise Conflict."""
    target = anchor["target"]
    before = anchor["context_before"]
    after = anchor["context_after"]
    hits = []
    n = len(target)
    for i in range(0, len(lines) - n + 1):
        if lines[i:i + n] != target:
            continue
        if before:
            if i < len(before) or lines[i - len(before):i] != before:
                continue
        if after:
            if lines[i + n:i + n + len(after)] != after:
                continue
        hits.append(i)
    if len(hits) != 1:
        raise Conflict("anchor %s in %s matched %d places (need exactly 1)" %
                       (anchor["id"], anchor["path"], len(hits)))
    return hits[0]


def insert_anchor_block(lines, block, anchor):
    """Insert block lines at anchor and return the insertion index."""
    if anchor["path"] != block["path"]:
        raise Conflict("block %s and anchor %s are in different files" %
                       (block["id"], anchor["id"]))
    pos = find_anchor(lines, anchor)
    index = pos + len(anchor["target"]) if anchor["placement"] == "after" else pos
    lines[index:index] = block["lines"]
    return index


def block_at_eof(lines, index, block):
    """True when the inserted block reaches the last line."""
    return index + len(block["lines"]) >= len(lines)


def apply_anchor_block_text(manifest, block_id, text):
    """Return text with one manifest block inserted at its anchor."""
    block = manifest["block"].get(block_id)
    if block is None:
        raise Conflict("block %s is not in the manifest" % block_id)
    anchor_id = block["anchor"]
    if anchor_id is None:
        raise Conflict("block %s has no anchor" % block_id)
    anchor = manifest["anchor"].get(anchor_id)
    if anchor is None:
        raise Conflict("block %s names an unknown anchor: %s" % (block_id, anchor_id))
    lines, newline, final = split_lines(text)
    at = insert_anchor_block(lines, block, anchor)
    if block_at_eof(lines, at, block) and not final:
        final = True
    return join_lines(lines, newline, final)


def load_json(path):
    try:
        return json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    except OSError as e:
        raise OverlayError("cannot read %s: %s" % (path, e))
    except json.JSONDecodeError as e:
        raise OverlayError("bad JSON in %s: %s" % (path, e))


def source_path(drop, rel):
    safe_rel(rel, "source")
    path = pathlib.Path(drop) / rel
    check_inside(path, pathlib.Path(drop).resolve(), "source")
    if not path.is_file():
        raise OverlayError("source file is missing: %s" % rel)
    return path


def load_manifest(manifest_path, drop):
    manifest_path = pathlib.Path(manifest_path).resolve()
    drop = pathlib.Path(drop).resolve()
    data = load_json(manifest_path)
    if not isinstance(data, dict):
        raise OverlayError("PATCHES.json must hold a JSON object")
    if data.get("format") != 1 or isinstance(data.get("format"), bool):
        raise OverlayError("PATCHES.json format must be 1")
    release = data.get("release")
    if not isinstance(release, str) or not release.strip():
        raise OverlayError("PATCHES.json release must be a non-empty string")
    for key in ("add", "block", "anchor", "setting"):
        if key in data and not isinstance(data[key], list):
            raise OverlayError("PATCHES.json %s must be a list" % key)

    anchors = {}
    for item in data.get("anchor", []):
        if not isinstance(item, dict):
            raise OverlayError("each anchor must be an object")
        aid = item.get("id")
        if not isinstance(aid, str) or not aid:
            raise OverlayError("an anchor has no id")
        if aid in anchors:
            raise OverlayError("duplicate anchor id: %s" % aid)
        path = safe_rel(item.get("path"), "anchor path")
        target = line_list(item.get("target"), "anchor %s target" % aid)
        if not target:
            raise OverlayError("anchor %s has no target" % aid)
        placement = item.get("placement", "after")
        if placement not in ("after", "before"):
            raise OverlayError("anchor %s placement must be after or before" % aid)
        anchors[aid] = {
            "id": aid,
            "path": path,
            "target": target,
            "placement": placement,
            "context_before": line_list(item.get("context_before"), "anchor %s context_before" % aid),
            "context_after": line_list(item.get("context_after"), "anchor %s context_after" % aid),
        }

    adds = {}
    add_paths = set()
    for item in data.get("add", []):
        if not isinstance(item, dict):
            raise OverlayError("each add entry must be an object")
        path = safe_rel(item.get("path"), "add path")
        if path in add_paths:
            raise OverlayError("duplicate add path: %s" % path)
        src_rel = item.get("source")
        src = source_path(drop, src_rel)
        want = item.get("sha256")
        if not isinstance(want, str) or not HEX_RE.match(want):
            raise OverlayError("add %s has a bad sha256" % path)
        raw = src.read_bytes()
        normalized = normalize(raw)
        got = sha256(normalized)
        if got != want:
            raise OverlayError("add %s: sha256 does not match %s (expected %s, got %s)" %
                               (path, src_rel, want, got))
        adds[path] = {
            "path": path,
            "source": src_rel,
            "sha256": want,
            "data": normalized,
            "text": text_bytes(raw),
        }
        add_paths.add(path)

    blocks = {}
    block_paths = set()
    for item in data.get("block", []):
        if not isinstance(item, dict):
            raise OverlayError("each block entry must be an object")
        bid = item.get("id")
        if not isinstance(bid, str) or not bid:
            raise OverlayError("a block has no id")
        if bid in blocks:
            raise OverlayError("duplicate block id: %s" % bid)
        path = safe_rel(item.get("path"), "block path")
        begin = item.get("begin")
        end = item.get("end")
        if not isinstance(begin, str) or not isinstance(end, str) or not begin or not end:
            raise OverlayError("block %s needs begin and end marker lines" % bid)
        src_rel = item.get("source")
        src = source_path(drop, src_rel)
        want = item.get("sha256")
        if not isinstance(want, str) or not HEX_RE.match(want):
            raise OverlayError("block %s has a bad sha256" % bid)
        raw = src.read_bytes()
        if not text_bytes(raw):
            raise OverlayError("block %s source must be text" % bid)
        normalized = raw.replace(b"\r\n", b"\n")
        got = sha256(normalized)
        if got != want:
            raise OverlayError("block %s: sha256 does not match %s (expected %s, got %s)" %
                               (bid, src_rel, want, got))
        text = normalized.decode("utf-8", "surrogateescape")
        if not text.endswith("\n"):
            raise OverlayError("block %s source must end with a newline" % bid)
        src_lines = text.splitlines()
        if not src_lines or src_lines[0] != begin or src_lines[-1] != end:
            raise OverlayError("block %s source must start with its begin marker and end with its end marker" % bid)
        if src_lines.count(begin) != 1 or src_lines.count(end) != 1:
            raise OverlayError("block %s source has duplicate marker lines" % bid)
        anchor = item.get("anchor")
        if anchor is not None:
            if not isinstance(anchor, str) or anchor not in anchors:
                raise OverlayError("block %s names an unknown anchor: %s" % (bid, anchor))
            if anchors[anchor]["path"] != path:
                raise OverlayError("block %s and anchor %s are in different files" % (bid, anchor))
        if path in adds:
            raise OverlayError("path %s is both added and blocked" % path)
        blocks[bid] = {
            "id": bid,
            "path": path,
            "begin": begin,
            "end": end,
            "source": src_rel,
            "sha256": want,
            "anchor": anchor,
            "text": text,
            "lines": src_lines,
        }
        block_paths.add(path)

    used = {b["anchor"] for b in blocks.values() if b["anchor"]}
    for aid in anchors:
        if aid not in used:
            raise OverlayError("anchor %s is not used by any block" % aid)

    if "parts" in data:
        parts = data["parts"]
        if not isinstance(parts, dict):
            raise OverlayError("PATCHES.json parts must be an object")
        extra = sorted(set(parts) - {"add-only", "glue"})
        if extra:
            raise OverlayError("PATCHES.json parts has an unknown key: %s" % extra[0])
        add_only = parts.get("add-only")
        glue = parts.get("glue")
        if not isinstance(add_only, list) or not all(isinstance(x, str) for x in add_only):
            raise OverlayError("PATCHES.json parts.add-only must be a list of paths")
        if not isinstance(glue, list) or not all(isinstance(x, str) for x in glue):
            raise OverlayError("PATCHES.json parts.glue must be a list of block ids")
        if sorted(add_only) != sorted(adds):
            raise OverlayError("PATCHES.json parts.add-only does not match its add list")
        if sorted(glue) != sorted(blocks):
            raise OverlayError("PATCHES.json parts.glue does not match its block list")

    settings = []
    seen_settings = set()
    for item in data.get("setting", []):
        if not isinstance(item, dict):
            raise OverlayError("each setting entry must be an object")
        key = item.get("key")
        if not isinstance(key, str) or not key.strip():
            raise OverlayError("a setting has no key")
        value = item.get("value", "")
        if not isinstance(value, str):
            raise OverlayError("setting %s value must be a string" % key)
        file_rel = safe_rel(item.get("file", "saves/mods.txt"), "setting file")
        if (file_rel, key) in seen_settings:
            raise OverlayError("duplicate setting %s in %s" % (key, file_rel))
        seen_settings.add((file_rel, key))
        settings.append({"key": key, "value": value, "file": file_rel})

    return {
        "release": release,
        "parts": {
            "add-only": sorted(adds),
            "glue": sorted(blocks),
        },
        "add": adds,
        "block": blocks,
        "anchor": anchors,
        "setting": settings,
    }


def load_state(state_path):
    if not state_path.is_file():
        return None
    data = load_json(state_path)
    if not isinstance(data, dict) or data.get("format") != STATE_FORMAT:
        raise Conflict("installer state %s has an unsupported format; refusing to guess" % state_path)
    if not isinstance(data.get("release"), str):
        raise Conflict("installer state %s has no release; refusing to guess" % state_path)
    added = data.get("added", {})
    blocks = data.get("blocks", {})
    settings = data.get("settings", [])
    if not isinstance(added, dict) or not isinstance(blocks, dict) or not isinstance(settings, list):
        raise Conflict("installer state %s is damaged; refusing to guess" % state_path)
    for rel, digest in added.items():
        try:
            safe_rel(rel, "state add path")
        except OverlayError as e:
            raise Conflict("installer state %s: %s" % (state_path, e))
        if not isinstance(digest, str) or not HEX_RE.match(digest):
            raise Conflict("installer state block hash is bad for %s; refusing to guess" % rel)
    for bid, info in blocks.items():
        if not isinstance(info, dict):
            raise Conflict("installer state block %s is damaged; refusing to guess" % bid)
        try:
            safe_rel(info.get("path"), "state block path")
        except OverlayError as e:
            raise Conflict("installer state %s: %s" % (state_path, e))
        if not isinstance(info.get("sha256"), str) or not HEX_RE.match(info["sha256"]):
            raise Conflict("installer state block %s has a bad hash; refusing to guess" % bid)
    for item in settings:
        if not isinstance(item, dict) or not isinstance(item.get("key"), str) or not isinstance(item.get("file"), str):
            raise Conflict("installer state settings are damaged; refusing to guess")
        if not isinstance(item.get("value", ""), str):
            raise Conflict("installer state setting %s is damaged; refusing to guess" % item.get("key"))
        try:
            safe_rel(item["file"], "state setting file")
        except OverlayError as e:
            raise Conflict("installer state %s: %s" % (state_path, e))
    recomp = data.get("recomp")
    if recomp is not None and (not isinstance(recomp, str) or not recomp):
        raise Conflict("installer state %s has a bad recomp path; refusing to guess" % state_path)
    return {
        "format": STATE_FORMAT,
        "release": data["release"],
        "recomp": recomp,
        "added": dict(added),
        "blocks": {k: {"path": v["path"], "sha256": v["sha256"]} for k, v in blocks.items()},
        "settings": [{"key": x["key"], "file": x["file"], "value": x.get("value", "")} for x in settings],
    }


def setting_key_value(line):
    s = line.strip()
    if not s or s[0] in "#;[":
        return None
    parts = re.split(r"[ \t=]+", s, maxsplit=1)
    if not parts or not parts[0]:
        return None
    return parts[0], (parts[1].strip() if len(parts) > 1 else "")


class Applier:
    def __init__(self, recomp, data, manifest_path, drop, dry_run=False):
        self.recomp = pathlib.Path(recomp).resolve()
        self.data = pathlib.Path(data).resolve()
        self.drop = pathlib.Path(drop).resolve()
        self.dry_run = dry_run
        self.manifest = load_manifest(manifest_path, self.drop)
        self.state_dir = self.data / STATE_DIR
        self.state_path = self.state_dir / STATE_NAME
        self.backup_dir = self.state_dir / BACKUP_DIR
        self.legacy_state = self.state_dir / LEGACY_STATE
        self.old_state = load_state(self.state_path)
        self.actions = []
        self.conflicts = []
        self.writes = {}
        self.deletes = set()
        self.backups = {}
        self._files = {}
        self.new_added = {}
        self.new_blocks = {}
        self.new_settings = []

    def target(self, root, rel):
        safe_rel(rel)
        path = root / rel
        check_inside(path, root, rel)
        return path

    def settings_path(self, rel):
        safe_rel(rel, "setting file")
        if rel == "saves/mods.txt":
            return pathlib.Path(d3_data.mods_file(self.data))
        return self.target(self.data, rel)

    def load_work(self, path):
        key = str(path)
        if key in self._files:
            return self._files[key]
        exists = path.is_file()
        if path.exists() and not exists:
            raise Conflict("not a regular file: %s" % path)
        raw = path.read_bytes() if exists else b""
        text = raw.replace(b"\r\n", b"\n").decode("utf-8", "surrogateescape") if exists else ""
        lines, _style, final = split_lines(text)
        newline = "\r\n" if b"\r\n" in raw else "\n"
        info = {
            "path": path,
            "exists": exists,
            "raw": raw,
            "lines": lines,
            "newline": newline,
            "final": final,
            "changed": False,
            "original": raw,
        }
        self._files[key] = info
        return info

    def save_work(self, info):
        text = join_lines(info["lines"], info["newline"], info["final"])
        return text.encode("utf-8", "surrogateescape")

    def add_backup(self, path, root):
        try:
            rel = path.relative_to(root)
        except ValueError:
            rel = pathlib.Path("external") / path.name
        backup = self.backup_dir / rel
        key = str(backup)
        if key not in self.backups and path.is_file():
            self.backups[key] = path.read_bytes()

    def find_markers(self, info, block):
        lines = info["lines"]
        begin = [i for i, line in enumerate(lines) if line == block["begin"]]
        end = [i for i, line in enumerate(lines) if line == block["end"]]
        if not begin and not end:
            return None, None
        if len(begin) != 1 or len(end) != 1 or begin[0] >= end[0]:
            raise Conflict("block %s in %s has broken markers; refusing to edit" %
                           (block["id"], block["path"]))
        return begin[0], end[0]

    def block_text_from_lines(self, lines, bi, ei):
        return ("\n".join(lines[bi:ei + 1]) + "\n").encode("utf-8", "surrogateescape")

    def plan_block(self, block):
        path = self.target(self.recomp, block["path"])
        info = self.load_work(path)
        old = self.old_state["blocks"].get(block["id"]) if self.old_state else None
        if old and old["path"] != block["path"]:
            raise Conflict("block %s moved from %s to %s; refusing to guess" %
                           (block["id"], old["path"], block["path"]))
        if not info["exists"]:
            raise Conflict("block %s needs file %s, but it is missing" %
                           (block["id"], block["path"]))
        bi, ei = self.find_markers(info, block)
        anchor = self.manifest["anchor"].get(block["anchor"]) if block["anchor"] else None
        if bi is not None:
            if anchor:
                # The block itself now sits between the anchor target and its context_after.
                without_block = info["lines"][:bi] + info["lines"][ei + 1:]
                try:
                    find_anchor(without_block, anchor)
                except Conflict as e:
                    raise Conflict("block %s: %s" % (block["id"], e))
            current = sha256(self.block_text_from_lines(info["lines"], bi, ei))
            if current == block["sha256"]:
                self.new_blocks[block["id"]] = {"path": block["path"], "sha256": current}
                return
            if old and current == old["sha256"]:
                self.actions.append("block %s: update in %s" % (block["id"], block["path"]))
                self.add_backup(path, self.recomp)
                info["lines"][bi:ei + 1] = block["lines"]
                info["changed"] = True
                self.new_blocks[block["id"]] = {"path": block["path"], "sha256": block["sha256"]}
                return
            raise Conflict("block %s in %s was changed by someone else; leaving it alone" %
                           (block["id"], block["path"]))
        if block["anchor"] is None:
            raise Conflict("block %s in %s has no markers and no anchor; rejecting" %
                           (block["id"], block["path"]))
        if old:
            raise Conflict("block %s in %s was in the installer state but its markers are gone; refusing to guess" %
                           (block["id"], block["path"]))
        anchor = self.manifest["anchor"][block["anchor"]]
        try:
            index = insert_anchor_block(info["lines"], block, anchor)
        except Conflict as e:
            raise Conflict("block %s: %s" % (block["id"], e))
        self.actions.append("block %s: insert %s anchor %s in %s" %
                            (block["id"], anchor["placement"], anchor["id"], block["path"]))
        self.add_backup(path, self.recomp)
        if block_at_eof(info["lines"], index, block) and not info["final"]:
            info["final"] = True
        info["changed"] = True
        self.new_blocks[block["id"]] = {"path": block["path"], "sha256": block["sha256"]}

    def plan_adds(self):
        for path_rel, item in self.manifest["add"].items():
            path = self.target(self.recomp, path_rel)
            old_hash = self.old_state["added"].get(path_rel) if self.old_state else None
            if path.exists():
                if not path.is_file():
                    raise Conflict("added path is not a regular file: %s" % path_rel)
                raw = path.read_bytes()
                current = sha256(normalize(raw)) if item["text"] else sha256(raw)
                if current == item["sha256"]:
                    # Only claim a matching file when an earlier D3RPC install added it.
                    if old_hash:
                        self.new_added[path_rel] = item["sha256"]
                    continue
                if old_hash and current == old_hash:
                    self.actions.append("add %s: update" % path_rel)
                    self.add_backup(path, self.recomp)
                    self.writes[path] = item["data"]
                    self.new_added[path_rel] = item["sha256"]
                    continue
                raise Conflict("added file %s was changed by someone else; leaving it alone" % path_rel)
            self.actions.append("add %s: create" % path_rel)
            self.writes[path] = item["data"]
            self.new_added[path_rel] = item["sha256"]

    def plan_old_removed(self):
        if not self.old_state:
            return
        for path_rel, digest in sorted(self.old_state["added"].items()):
            if path_rel in self.manifest["add"]:
                continue
            path = self.target(self.recomp, path_rel)
            if not path.exists():
                continue
            if not path.is_file():
                raise Conflict("previously added path is not a regular file: %s" % path_rel)
            raw = path.read_bytes()
            current = sha256(normalize(raw))
            if current != digest and sha256(raw) != digest:
                raise Conflict("previously added file %s was changed; refusing to remove it" % path_rel)
            self.actions.append("add %s: remove (no longer in release)" % path_rel)
            self.add_backup(path, self.recomp)
            self.deletes.add(path)
        for bid, info in sorted(self.old_state["blocks"].items()):
            if bid in self.manifest["block"]:
                continue
            path = self.target(self.recomp, info["path"])
            if not path.is_file():
                raise Conflict("block %s in %s was removed from a missing file; refusing to guess" %
                               (bid, info["path"]))
            work = self.load_work(path)
            block = {"id": bid, "path": info["path"], "begin": "// D3RPC-BEGIN:" + bid,
                     "end": "// D3RPC-END:" + bid}
            # Marker style may be CMake comments. Find the marker by ID suffix.
            begin = [i for i, line in enumerate(work["lines"]) if line.endswith("D3RPC-BEGIN:" + bid)]
            end = [i for i, line in enumerate(work["lines"]) if line.endswith("D3RPC-END:" + bid)]
            if len(begin) != 1 or len(end) != 1 or begin[0] >= end[0]:
                raise Conflict("block %s in %s has missing or broken markers; refusing to guess" %
                               (bid, info["path"]))
            bi, ei = begin[0], end[0]
            current = sha256(self.block_text_from_lines(work["lines"], bi, ei))
            if current != info["sha256"]:
                raise Conflict("block %s in %s was changed by someone else; refusing to remove it" %
                               (bid, info["path"]))
            self.actions.append("block %s: remove from %s (no longer in release)" % (bid, info["path"]))
            self.add_backup(path, self.recomp)
            del work["lines"][bi:ei + 1]
            work["changed"] = True

    def plan_blocks(self):
        for bid, block in self.manifest["block"].items():
            try:
                self.plan_block(block)
            except Conflict as e:
                self.conflicts.append(str(e))
                continue

    def plan_settings(self):
        records = {}
        if self.old_state:
            for item in self.old_state["settings"]:
                records[(item["file"], item["key"])] = item["value"]
        handled = set()
        for item in self.manifest["setting"]:
            path = self.settings_path(item["file"])
            info = self.load_work(path)
            found = False
            for line in info["lines"]:
                kv = setting_key_value(line)
                if kv and kv[0] == item["key"]:
                    found = True
                    break
            key_id = (item["file"], item["key"])
            handled.add(key_id)
            if found:
                if key_id in records:
                    self.new_settings.append({"key": item["key"], "file": item["file"],
                                              "value": records[key_id]})
                continue
            self.actions.append("setting %s: add in %s" % (item["key"], item["file"]))
            self.add_backup(path, self.data)
            info["lines"].append("%s = %s" % (item["key"], item["value"]))
            info["final"] = True
            info["changed"] = True
            records[key_id] = item["value"]
            self.new_settings.append({"key": item["key"], "file": item["file"],
                                      "value": item["value"]})
        for (file_rel, key), value in sorted(records.items()):
            if (file_rel, key) not in handled:
                self.new_settings.append({"key": key, "file": file_rel, "value": value})
        self.clean_old_settings()

    def clean_old_settings(self):
        if not self.old_state:
            return
        shared = self.settings_path("saves/mods.txt").resolve()
        legacy = (self.data / "saves" / "mods.txt").resolve()
        if shared == legacy or not legacy.is_file():
            return
        old_items = [x for x in self.old_state["settings"] if x.get("file") == "saves/mods.txt"]
        if not old_items:
            return
        wanted = set((x["key"], x.get("value", "")) for x in old_items)
        info = self.load_work(legacy)
        kept = []
        removed = set()
        for line in info["lines"]:
            kv = setting_key_value(line)
            if kv and kv in wanted:
                removed.add(kv[0])
                continue
            kept.append(line)
        if removed:
            self.add_backup(legacy, self.data)
            info["lines"] = kept
            info["changed"] = True
            for key in sorted(removed):
                self.actions.append("setting %s: remove old copy from saves/mods.txt" % key)

    def run(self):
        if self.legacy_state.is_file() and not self.state_path.is_file():
            raise Conflict("old installer state found in %s; uninstall with the old installer first" %
                           self.legacy_state)
        if self.old_state and self.old_state.get("recomp"):
            try:
                old_recomp = pathlib.Path(self.old_state["recomp"]).resolve()
            except OSError as e:
                raise Conflict("cannot read the NSD3Recomp folder in installer state: %s" % e)
            if old_recomp != self.recomp:
                raise Conflict("D3RPC is installed into %s, not %s; use the same --recomp folder, or uninstall first" %
                               (old_recomp, self.recomp))
        try:
            self.plan_adds()
            self.plan_old_removed()
            self.plan_blocks()
            self.plan_settings()
        except Conflict as e:
            self.conflicts.append(str(e))
        except OverlayError as e:
            raise
        for info in self._files.values():
            if info["changed"]:
                self.writes[info["path"]] = self.save_work(info)

        if self.conflicts:
            for line in self.conflicts:
                print("CONFLICT: " + line)
            return 1
        if self.dry_run:
            if not self.actions and not self.writes and not self.deletes:
                print("No changes.")
            else:
                for line in self.actions:
                    print("would " + line)
                for path in sorted(self.writes):
                    if not any(str(path) in a for a in self.actions):
                        print("would write %s" % path)
                for path in sorted(self.deletes):
                    print("would remove %s" % path)
            return 0

        # Back up the old state, then apply all planned writes atomically.
        try:
            if self.state_path.is_file():
                self.backups[str(self.backup_dir / "state.json")] = self.state_path.read_bytes()
            for backup, data in self.backups.items():
                bpath = pathlib.Path(backup)
                if not bpath.exists():
                    atomic_write(bpath, data)
            for path, data in self.writes.items():
                mode = path.stat().st_mode & 0o7777 if path.is_file() else 0o644
                atomic_write(path, data, mode)
            for path in self.deletes:
                if path.exists():
                    path.unlink()
            state = {
                "format": STATE_FORMAT,
                "release": self.manifest["release"],
                "recomp": str(self.recomp),
                "added": dict(sorted(self.new_added.items())),
                "blocks": {k: dict(v) for k, v in sorted(self.new_blocks.items())},
                "settings": sorted(self.new_settings, key=lambda x: (x["file"], x["key"])),
            }
            atomic_write(self.state_path, (json.dumps(state, indent=2, sort_keys=True) + "\n").encode("utf-8"), 0o644)
        except OSError as e:
            raise Conflict("cannot write the overlay: %s" % e)
        for line in self.actions:
            print(line)
        if not self.actions and not self.writes and not self.deletes:
            print("Already up to date.")
        else:
            print("D3RPC overlay %s applied." % self.manifest["release"])
        return 0


def uninstall(recomp, data, dry_run=False):
    recomp = pathlib.Path(recomp).resolve()
    data = pathlib.Path(data).resolve()
    state_dir = data / STATE_DIR
    state_path = state_dir / STATE_NAME
    if not state_path.is_file():
        raise Conflict("D3RPC overlay state is missing: %s" % state_path)
    state = load_state(state_path)
    if state.get("recomp"):
        try:
            old_recomp = pathlib.Path(state["recomp"]).resolve()
        except OSError as e:
            raise Conflict("cannot read the NSD3Recomp folder in installer state: %s" % e)
        if old_recomp != recomp:
            raise Conflict("installer state belongs to %s, not %s" % (old_recomp, recomp))
    actions = []
    skipped = []
    writes = {}
    deletes = set()
    work_files = {}

    def work_for(path):
        key = str(path)
        if key not in work_files:
            exists = path.is_file()
            raw = path.read_bytes() if exists else b""
            text = raw.replace(b"\r\n", b"\n").decode("utf-8", "surrogateescape") if exists else ""
            lines, _style, final = split_lines(text)
            newline = "\r\n" if b"\r\n" in raw else "\n"
            work_files[key] = {"path": path, "exists": exists, "raw": raw, "lines": lines,
                               "newline": newline, "final": final, "changed": False}
        return work_files[key]

    for rel, digest in sorted(state["added"].items()):
        path = recomp / safe_rel(rel, "state add path")
        check_inside(path, recomp, rel)
        if not path.is_file():
            skipped.append("added file %s is already gone" % rel)
            continue
        raw = path.read_bytes()
        if sha256(normalize(raw)) == digest or sha256(raw) == digest:
            deletes.add(path)
            actions.append("remove added file %s" % rel)
        else:
            skipped.append("left changed added file %s" % rel)

    for bid, info in sorted(state["blocks"].items()):
        rel = safe_rel(info["path"], "state block path")
        path = recomp / rel
        check_inside(path, recomp, rel)
        if not path.is_file():
            skipped.append("left block %s: %s is missing" % (bid, rel))
            continue
        work = work_for(path)
        lines = work["lines"]
        begin = [i for i, line in enumerate(lines) if line.endswith("D3RPC-BEGIN:" + bid)]
        end = [i for i, line in enumerate(lines) if line.endswith("D3RPC-END:" + bid)]
        if len(begin) != 1 or len(end) != 1 or begin[0] >= end[0]:
            skipped.append("left block %s in %s: markers are missing or changed" % (bid, rel))
            continue
        bi, ei = begin[0], end[0]
        current = sha256(("\n".join(lines[bi:ei + 1]) + "\n").encode("utf-8", "surrogateescape"))
        if current != info["sha256"]:
            skipped.append("left block %s in %s: text was changed" % (bid, rel))
            continue
        del lines[bi:ei + 1]
        work["changed"] = True
        actions.append("remove block %s from %s" % (bid, rel))

    for item in state["settings"]:
        rel = safe_rel(item["file"], "state setting file")
        paths = []
        if rel == "saves/mods.txt":
            paths.append(pathlib.Path(d3_data.mods_file(data)).resolve())
            legacy = (data / "saves" / "mods.txt").resolve()
            if legacy not in paths:
                paths.append(legacy)
        else:
            path = data / rel
            check_inside(path, data, rel)
            paths.append(path.resolve())
        for path in paths:
            if not path.is_file():
                continue
            work = work_for(path)
            kept = []
            removed = 0
            for line in work["lines"]:
                kv = setting_key_value(line)
                if kv and kv[0] == item["key"] and kv[1] == item.get("value", ""):
                    removed += 1
                    continue
                kept.append(line)
            if removed:
                work["lines"] = kept
                work["changed"] = True
                actions.append("remove setting %s from %s" % (item["key"], rel))
            elif any((setting_key_value(line) or ("", ""))[0] == item["key"] for line in work["lines"]):
                skipped.append("left changed setting %s in %s" % (item["key"], rel))

    for work in work_files.values():
        if work["changed"]:
            path = work["path"]
            if work["exists"]:
                mode = path.stat().st_mode & 0o7777 if path.is_file() else 0o644
                payload = join_lines(work["lines"], work["newline"], work["final"]).encode("utf-8", "surrogateescape")
                writes[path] = (payload, mode)
            else:
                writes[path] = (b"\n".join(x.encode("utf-8", "surrogateescape") for x in work["lines"]) + b"\n", 0o644)

    if dry_run:
        for line in actions:
            print("would " + line)
        for line in skipped:
            print("SKIP: " + line)
        if not actions:
            print("No changes.")
        return 0
    for path in deletes:
        if path.exists():
            path.unlink()
    for path, (payload, mode) in writes.items():
        atomic_write(path, payload, mode)
    try:
        state_path.unlink()
        backup_dir = state_dir / BACKUP_DIR
        if backup_dir.is_dir():
            shutil.rmtree(backup_dir)
    except OSError as e:
        raise Conflict("cannot remove installer state: %s" % e)
    try:
        state_dir.rmdir()
    except OSError:
        pass
    for line in actions:
        print(line)
    for line in skipped:
        print("SKIP: " + line)
    print("D3RPC overlay uninstalled.")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="Apply the D3RPC add-only source overlay.")
    sub = ap.add_subparsers(dest="command", required=True)
    a = sub.add_parser("apply", help="apply the release manifest")
    a.add_argument("--recomp", required=True, help="NSD3Recomp folder that holds src/recomp")
    a.add_argument("--data", required=True, help="game data folder (saves/ is made for settings if missing)")
    a.add_argument("--manifest", required=True, help="PATCHES.json")
    a.add_argument("--drop", required=True, help="release drop folder that holds PATCHES.json files")
    a.add_argument("--dry-run", action="store_true", help="print changes and conflicts, write nothing")
    u = sub.add_parser("uninstall", help="remove added files, blocks and settings safely")
    u.add_argument("--recomp", required=True, help="NSD3Recomp folder that holds src/recomp")
    u.add_argument("--data", required=True, help="game data folder")
    u.add_argument("--dry-run", action="store_true", help="print changes, write nothing")
    args = ap.parse_args(argv)
    try:
        if not pathlib.Path(args.recomp).is_dir():
            raise OverlayError("NSD3Recomp folder not found: %s" % args.recomp)
        if not pathlib.Path(args.data).is_dir():
            raise OverlayError("data folder not found: %s" % args.data)
        if not d3_data.is_data_folder(args.data):
            raise OverlayError("not a game data folder (no saves/ or setup build in it): %s" % args.data)
        if args.command == "apply":
            return Applier(args.recomp, args.data, args.manifest, args.drop, args.dry_run).run()
        return uninstall(args.recomp, args.data, args.dry_run)
    except Conflict as e:
        print("CONFLICT: %s" % e)
        return 1
    except OverlayError as e:
        print("error: %s" % e, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
