#!/usr/bin/env python3
"""Write a zip of a folder, and print its sha256 for SHA256SUMS.txt.

  python3 tools/make-zip.py <folder> <archive.zip>

The entries are the folder's own name and its files, as `zip -r` writes them
(`D3RPC/...`), so an archive made here and one made with zip unpack the same.
It keeps the build independent of a `zip` program being installed.
"""
import hashlib
import os
import sys
import zipfile


def main():
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    folder, archive = sys.argv[1], sys.argv[2]
    folder = os.path.abspath(folder)
    top = os.path.dirname(folder)

    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
        for path, dirs, files in os.walk(folder):
            dirs.sort()
            files.sort()
            rel = os.path.relpath(path, top).replace(os.sep, "/")
            z.write(path, rel + "/")
            for name in files:
                z.write(os.path.join(path, name), rel + "/" + name)

    digest = hashlib.sha256()
    with open(archive, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    print("%s  %s" % (digest.hexdigest(), os.path.basename(archive)))


if __name__ == "__main__":
    main()
