"""Small shared helpers for the apparatus-and-technical-route skill.

All scripts in this package are plain Python 3 (no third-party imports here)
so the deterministic parts run anywhere Python 3 is available.  Rendering is
handled by render.py, which tries optional backends.
"""
from __future__ import annotations

import datetime
import json
import os
import sys


def eprint(*args, **kwargs):
    """Print to stderr so stdout stays machine-readable."""
    print(*args, file=sys.stderr, **kwargs)


def load_json(path):
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def save_json(obj, path):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=2)
    os.replace(tmp, path)
    return path


def save_text(text, path):
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return path


def read_text(path):
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()


def now_iso():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def file_size(path):
    try:
        return os.path.getsize(path)
    except OSError:
        return None


def is_pdf_bytes(path):
    """Cheap magic-number check for a real PDF file."""
    try:
        with open(path, "rb") as fh:
            head = fh.read(5)
        return head.startswith(b"%PDF-")
    except OSError:
        return False


def is_png_bytes(path):
    """Parse the PNG signature + IHDR width/height without Pillow."""
    try:
        with open(path, "rb") as fh:
            head = fh.read(24)
    except OSError:
        return None
    sig = b"\x89PNG\r\n\x1a\n"
    if not head.startswith(sig):
        return None
    if len(head) < 24 or head[12:16] != b"IHDR":
        return None
    w = int.from_bytes(head[16:20], "big")
    h = int.from_bytes(head[20:24], "big")
    return (w, h)


def is_svg_bytes(path):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            head = fh.read(512)
        return head.lstrip().startswith("<?xml") or "<svg" in head[:200]
    except OSError:
        return False
