#!/usr/bin/env python3
"""Build the D3RPC board deploy zip.

  python3 bot/package.py [output.zip]

The zip holds the files the bot host needs at its top level: bot.py, board.py,
requirements.txt and classes/*.png, plus LICENSE and NOTICE.txt. It never holds
bot.txt, tests or extra files.

Entry order, timestamps and modes are fixed, so the same bot files and
Python/zlib build give the same bytes. tools/package.sh runs this to put
d3rpc-board.zip in every new D3RPC release, and the updater verifies its size
and SHA-256 with the other release files.
"""
import hashlib
import os
import stat
import sys
import zipfile

ZIP_DATE = (2020, 1, 1, 0, 0, 0)
CLASSES = (
    "barbarian.png", "crusader.png", "demon_hunter.png", "monk.png",
    "necromancer.png", "witch_doctor.png", "wizard.png",
)
FILES = [
    "bot.py", "board.py", "requirements.txt", "LICENSE", "NOTICE.txt",
] + ["classes/" + name for name in CLASSES]


def build(out, here=None):
    here = os.path.abspath(here or os.path.dirname(os.path.abspath(__file__)))
    problems = []
    for rel in FILES:
        if not os.path.isfile(os.path.join(here, rel)):
            problems.append("missing file: " + rel)
    class_dir = os.path.join(here, "classes")
    found = sorted(name for name in os.listdir(class_dir) if name.endswith(".png")) \
        if os.path.isdir(class_dir) else []
    if found != sorted(CLASSES):
        missing = sorted(set(CLASSES) - set(found))
        extra = sorted(set(found) - set(CLASSES))
        if missing:
            problems.append("missing class pictures: " + ", ".join(missing))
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
            entry = zipfile.ZipInfo(rel, ZIP_DATE)
            entry.create_system = 3
            entry.external_attr = (stat.S_IFREG | 0o644) << 16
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
