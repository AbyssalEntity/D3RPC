#!/usr/bin/env python3
"""Write a zip of a folder, and print its sha256 for SHA256SUMS.txt.

  python3 tools/make-zip.py <folder> <archive.zip>

The entries are the folder's own name and its files, as `zip -r` writes them
(`D3RPC/...`), so an archive made here and one made with zip unpack the same.
It keeps the build independent of a `zip` program being installed.

Timestamps are fixed to 2020-01-01 (the date NSD3Recomp also uses) so the same
source and files always give the same bytes. That lets the updater compare a
rebuilt file with the file on the release page.
"""
import hashlib
import os
import stat
import sys
import zipfile

ZIP_DATE = (2020, 1, 1, 0, 0, 0)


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
            entry = zipfile.ZipInfo(rel + "/", ZIP_DATE)
            entry.create_system = 3
            entry.external_attr = ((stat.S_IFDIR | 0o755) << 16) | 0x10
            z.writestr(entry, b"")
            for name in files:
                full = os.path.join(path, name)
                info = os.stat(full)
                entry = zipfile.ZipInfo(rel + "/" + name, ZIP_DATE)
                entry.create_system = 3
                entry.external_attr = (stat.S_IFREG | stat.S_IMODE(info.st_mode)) << 16
                entry.compress_type = zipfile.ZIP_DEFLATED
                with open(full, "rb") as f:
                    z.writestr(entry, f.read())

    digest = hashlib.sha256()
    with open(archive, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    print("%s  %s" % (digest.hexdigest(), os.path.basename(archive)))


if __name__ == "__main__":
    main()
