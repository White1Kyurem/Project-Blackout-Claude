#!/usr/bin/env python3
"""Packs dayz/PB_EventBillboard into a PBO without DayZ Tools.

    python3 dayz/tools/pack_pbo.py

Writes dayz/build/@PB_EventBillboard/addons/PB_EventBillboard.pbo (plus mod.cpp in the mod folder).

The files are stored as they are: config.cpp stays text and the model stays MLOD (not binarized).
The game reads both; Addon Builder with "Binarize" gives smaller, faster loading files if you have
DayZ Tools. Sign the PBO afterwards with your own key (DS Utils / DSSignFile).
"""

from __future__ import annotations

import hashlib
import struct
from pathlib import Path

DAYZ_DIR = Path(__file__).resolve().parents[1]
ADDON = "PB_EventBillboard"
SOURCE = DAYZ_DIR / ADDON
MOD_DIR = DAYZ_DIR / "build" / f"@{ADDON}"
OUTPUT = MOD_DIR / "addons" / f"{ADDON}.pbo"
PACKED = {".cpp", ".cfg", ".p3d", ".paa", ".rvmat"}

MOD_CPP = """name = "PB Event Billboard";
author = "Project Blackout";
tooltip = "Event billboards for Project Blackout";
overview = "Double-sided event billboard (David's Deathmatch).";
"""


def entry(name: str, size: int) -> bytes:
    # name, packing method, original size, reserved, timestamp, data size
    return name.encode("ascii") + b"\0" + struct.pack("<5I", 0, size, 0, 0, size)


def main():
    files = sorted((p for p in SOURCE.rglob("*") if p.is_file() and p.suffix.lower() in PACKED),
                   key=lambda p: str(p.relative_to(SOURCE)).lower())
    names = [str(p.relative_to(SOURCE)).replace("/", "\\") for p in files]
    blobs = [p.read_bytes() for p in files]

    header = bytearray(b"\0" + struct.pack("<5I", 0x56657273, 0, 0, 0, 0))   # "Vers" header
    header += b"prefix\0" + ADDON.encode("ascii") + b"\0" + b"\0"              # extensions, then end
    for name, blob in zip(names, blobs):
        header += entry(name, len(blob))
    header += b"\0" + struct.pack("<5I", 0, 0, 0, 0, 0)                       # end of headers

    body = bytes(header) + b"".join(blobs)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_bytes(body + b"\0" + hashlib.sha1(body).digest())
    (MOD_DIR / "mod.cpp").write_text(MOD_CPP)
    (MOD_DIR / "keys").mkdir(exist_ok=True)
    for name, blob in zip(names, blobs):
        print(f"  {name:45s} {len(blob):>9,d} bytes")
    print(f"{OUTPUT.relative_to(DAYZ_DIR)}  {OUTPUT.stat().st_size:,d} bytes, prefix {ADDON}")


if __name__ == "__main__":
    main()
