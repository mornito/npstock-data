#!/usr/bin/env python3
"""Reconstruct data/*.csv.gz from data-b64/*.b64.NNN parts and verify SHA256."""
import base64, hashlib, pathlib, sys
root = pathlib.Path(__file__).resolve().parent.parent
out = root / "data"; out.mkdir(exist_ok=True)
ok = True
for line in (root / "data-b64" / "INDEX.txt").read_text().splitlines():
    name, size, sha, count = line.split()
    blob = b"".join((root / "data-b64" / f"{name}.b64.{i:03d}").read_bytes()
                    for i in range(1, int(count) + 1))
    raw = base64.b64decode(blob)
    good = len(raw) == int(size) and hashlib.sha256(raw).hexdigest() == sha
    print(name, "OK" if good else "MISMATCH")
    ok = ok and good
    if good: (out / name).write_bytes(raw)
sys.exit(0 if ok else 1)
