#!/usr/bin/env python3
"""Check that an image's file list holds only what belongs in it.

Usage: python3 tools/check_image_files.py normal|web FILE
FILE is the output of: docker run --rm IMAGE sh -c 'find /app -type f | LC_ALL=C sort'
"""
from __future__ import annotations

import pathlib
import sys

ALLOWED = {
    "normal": (
        "captionarr/",
        "tools/",
        "tests/",
        "web/",
        "LICENSE",
        "requirements-speech.txt",
        "requirements-web.txt",
    ),
    "web": (
        "captionarr/",
        "web/",
        "LICENSE",
        "requirements-web.txt",
    ),
}


def offenders(kind: str, lines) -> list[str]:
    prefixes = ALLOWED[kind]
    bad = []
    for raw in lines:
        line = raw.strip()
        if not line:
            continue
        if not line.startswith("/app/"):
            bad.append(line)
            continue
        rel = line[len("/app/"):]
        if not any(rel == p or (p.endswith("/") and rel.startswith(p)) for p in prefixes):
            bad.append(line)
    return bad


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 2 or args[0] not in ALLOWED:
        print(__doc__.strip().splitlines()[2])
        return 2
    kind, file = args
    lines = pathlib.Path(file).read_text(encoding="utf-8").splitlines()
    bad = offenders(kind, lines)
    if bad:
        print(f"not allowed in the {kind} image ({len(bad)}):")
        for item in bad[:20]:
            print("  " + item)
        return 1
    print(f"ok: {kind} image has {len([x for x in lines if x.strip()])} allowed files")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
