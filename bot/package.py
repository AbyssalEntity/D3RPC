#!/usr/bin/env python3
"""Build the D3RPC board deploy zip.

  python3 bot/package.py [output.zip]

The zip holds the files the bot host needs at its top level: bot.py, board.py,
requirements.txt and classes/*.png, plus LICENSE and NOTICE.txt. It never holds
bot.txt, tests or extra files. Python files in the zip have comments and blank
lines removed; PNG files are stored as-is. The source files keep their comments.

Entry order, timestamps and modes are fixed, so the same bot files and
Python/zlib build give the same bytes. This is a local build tool; D3RPC
release files do not include the bot zip.
"""
import hashlib
import io
import os
import stat
import sys
import tokenize
import zipfile

ZIP_DATE = (2020, 1, 1, 0, 0, 0)
CLASSES = (
    "barbarian.png", "crusader.png", "demon_hunter.png", "monk.png",
    "necromancer.png", "witch_doctor.png", "wizard.png",
)
FILES = [
    "bot.py", "board.py", "requirements.txt", "LICENSE", "NOTICE.txt",
] + ["classes/" + name for name in CLASSES]

def strip_python(text):
    comments = {}
    protected = set()
    for token in tokenize.generate_tokens(io.StringIO(text).readline):
        if token.type == tokenize.COMMENT:
            comments.setdefault(token.start[0], token.start[1])
        if token.end[0] > token.start[0]:
            protected.update(range(token.start[0], token.end[0] + 1))
    kept = []
    for number, line in enumerate(text.splitlines(keepends=True), 1):
        if number in comments:
            ending = line[len(line.rstrip("\r\n")):]
            line = line[:comments[number]].rstrip() + ending
        if number in protected:
            kept.append(line)
        elif line.strip():
            kept.append(line)
    return "".join(kept)

def build(out, here=None):
    here = os.path.abspath(here or os.path.dirname(os.path.abspath(__file__)))
    missing = [rel for rel in FILES if not os.path.isfile(os.path.join(here, rel))]
    class_dir = os.path.join(here, "classes")
    found = sorted(name for name in os.listdir(class_dir) if name.endswith(".png")) \
        if os.path.isdir(class_dir) else []
    extra = sorted(set(found) - set(CLASSES))
    problems = []
    if missing:
        problems.append("missing files: " + ", ".join(missing))
    if extra:
        problems.append("extra class pictures: " + ", ".join(extra))
    if problems:
        raise SystemExit("FAIL: " + "; ".join(problems))

    parent = os.path.dirname(os.path.abspath(out))
    if parent:
        os.makedirs(parent, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for rel in sorted(FILES):
            with open(os.path.join(here, rel), "rb") as f:
                data = f.read()
            if rel.endswith(".py"):
                data = strip_python(data.decode("utf-8")).encode("utf-8")
            entry = zipfile.ZipInfo(rel, ZIP_DATE)
            entry.create_system = 3
            entry.external_attr = (stat.S_IFREG | 0o644) << 16
            if rel.endswith(".png"):
                entry.compress_type = zipfile.ZIP_STORED
                z.writestr(entry, data, compress_type=zipfile.ZIP_STORED)
            else:
                entry.compress_type = zipfile.ZIP_DEFLATED
                z.writestr(entry, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)

    digest = hashlib.sha256()
    with open(out, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest(), os.path.getsize(out)

def main():
    if len(sys.argv) > 2:
        raise SystemExit(__doc__)
    here = os.path.dirname(os.path.abspath(__file__))
    out = os.path.abspath(sys.argv[1]) if len(sys.argv) == 2 \
        else os.path.join(here, "d3rpc-board.zip")
    digest, _ = build(out, here)
    print("%s  %s" % (digest, os.path.basename(out)))

if __name__ == "__main__":
    main()
