#!/usr/bin/env python3
"""Check local Markdown links and heading anchors in README.md and docs/*.md."""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
LINK = re.compile(r"!?\[[^\]]*\]\(\s*(<[^>]*>|[^)\s]+)(?:\s+[\"'][^)]*[\"'])?\s*\)")
FENCE = re.compile(r"^\s*(```|~~~)")
HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")


def lines_without_fences(text):
    fenced = False
    for number, line in enumerate(text.splitlines(), 1):
        if FENCE.match(line):
            fenced = not fenced
            continue
        if not fenced:
            yield number, line


def heading_slugs(text):
    seen = {}
    slugs = set()
    for _, line in lines_without_fences(text):
        match = HEADING.match(line)
        if not match:
            continue
        title = match.group(2).strip()
        title = re.sub(r"`([^`]*)`", r"\1", title)
        title = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", title)
        title = title.lower()
        base = "".join(ch for ch in title if ch.isalnum() or ch in "-_ ")
        base = base.replace(" ", "-")
        count = seen.get(base, 0)
        seen[base] = count + 1
        slugs.add(base if count == 0 else "%s-%d" % (base, count))
    return slugs


def main():
    files = [ROOT / "README.md"] + sorted((ROOT / "docs").glob("*.md"))
    broken = []
    checked = 0
    slug_cache = {}
    for path in files:
        text = path.read_text(encoding="utf-8")
        for number, line in lines_without_fences(text):
            for match in LINK.finditer(line):
                target = match.group(1)
                if target.startswith("<") and target.endswith(">"):
                    target = target[1:-1]
                if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", target) or target.startswith("//"):
                    continue
                if not target:
                    continue
                target_path, _, anchor = target.partition("#")
                if not target_path:
                    resolved = path
                elif target_path.startswith("/"):
                    resolved = ROOT / target_path.lstrip("/")
                else:
                    resolved = (path.parent / target_path).resolve()
                checked += 1
                if not resolved.exists():
                    broken.append("%s:%d: missing file %s" % (path.relative_to(ROOT), number, target))
                    continue
                if resolved.is_dir():
                    continue
                if anchor and resolved.suffix.lower() == ".md":
                    if resolved not in slug_cache:
                        slug_cache[resolved] = heading_slugs(resolved.read_text(encoding="utf-8"))
                    if anchor not in slug_cache[resolved]:
                        broken.append("%s:%d: missing anchor %s" % (path.relative_to(ROOT), number, target))
    if broken:
        for item in broken:
            print("FAIL " + item)
        print("docs test: %d broken link(s) or anchor(s)" % len(broken))
        return 1
    print("docs test: ok, %d local link(s) checked" % checked)
    return 0


if __name__ == "__main__":
    sys.exit(main())
