#!/usr/bin/env python3
"""Lightweight read-only watcher that snapshots every saved .kicad_pcb and .kicad_sch."""
import hashlib
import json
import os
import shutil
import time
from pathlib import Path

PROJECTS_DIR = Path(os.environ.get("PROJECTS_DIR", "./projects"))
SNAP_DIR = Path(os.environ.get("SNAP_DIR", "./snapshots"))
LOG_FILE = SNAP_DIR / "events.jsonl"

SNAP_DIR.mkdir(parents=True, exist_ok=True)
seen_hashes: dict[str, str] = {}
frame_idx = 0

def sha256_file(path: Path) -> str | None:
    try:
        h = hashlib.sha256()
        with path.open("rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                h.update(chunk)
        return h.hexdigest()
    except OSError:
        return None

print(f"[recorder] watching {PROJECTS_DIR} -> {SNAP_DIR}", flush=True)

while True:
    try:
        for root, dirs, files in os.walk(PROJECTS_DIR):
            # skip hidden/temp dirs
            dirs[:] = [d for d in dirs if not d.startswith(".") and d != "node_modules"]
            for name in files:
                if not (name.endswith(".kicad_pcb") or name.endswith(".kicad_sch")):
                    continue
                p = Path(root) / name
                rel = str(p.relative_to(PROJECTS_DIR))
                digest = sha256_file(p)
                if not digest or seen_hashes.get(rel) == digest:
                    continue
                seen_hashes[rel] = digest
                frame_idx += 1
                ts = time.time()
                ext = ".kicad_pcb" if name.endswith(".kicad_pcb") else ".kicad_sch"
                out_name = f"{frame_idx:04d}_{int(ts)}_{name}"
                out_path = SNAP_DIR / out_name
                try:
                    shutil.copy2(p, out_path)
                    rec = {
                        "frame": frame_idx,
                        "ts": ts,
                        "iso": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts)),
                        "rel": rel,
                        "ext": ext,
                        "sha256": digest,
                        "size": out_path.stat().st_size,
                        "snapshot": out_name,
                    }
                    with LOG_FILE.open("a") as lf:
                        lf.write(json.dumps(rec) + "\n")
                    print(f"[recorder] #{frame_idx:04d} {rel} ({rec['size']} B)", flush=True)
                except OSError:
                    pass
    except Exception as e:
        print(f"[recorder] error: {e}", flush=True)
    time.sleep(1.0)
