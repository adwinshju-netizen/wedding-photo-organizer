"""Minimal JPEG EXIF reader using only the Python standard library.

Reads the few fields a photo organizer needs: capture date
(DateTimeOriginal, falling back to DateTime), camera make and model.
Returns an empty dict for non-JPEG files or unreadable EXIF instead of
raising, so callers can fall back to file modification time.
"""

from __future__ import annotations

import struct
from datetime import datetime
from pathlib import Path

# EXIF/TIFF tag ids we care about.
_TAG_MAKE = 0x010F
_TAG_MODEL = 0x0110
_TAG_DATETIME = 0x0132
_TAG_EXIF_IFD = 0x8769
_TAG_DATETIME_ORIGINAL = 0x9003

_TYPE_SIZES = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 7: 1, 9: 4, 10: 8}


def _read_ifd(data: bytes, offset: int, endian: str) -> dict[int, object]:
    """Read one TIFF IFD at *offset*, returning {tag: value} for ASCII/LONG."""
    entries: dict[int, object] = {}
    if offset + 2 > len(data):
        return entries
    (count,) = struct.unpack_from(endian + "H", data, offset)
    pos = offset + 2
    for _ in range(count):
        if pos + 12 > len(data):
            break
        tag, typ, num = struct.unpack_from(endian + "HHI", data, pos)
        raw_value = data[pos + 8 : pos + 12]
        size = _TYPE_SIZES.get(typ, 1) * num
        if size > 4:
            (value_offset,) = struct.unpack(endian + "I", raw_value)
            value_bytes = data[value_offset : value_offset + size]
        else:
            value_bytes = raw_value[:size]
        if typ == 2:  # ASCII
            entries[tag] = value_bytes.split(b"\x00")[0].decode("utf-8", "replace").strip()
        elif typ == 4 and num == 1:  # LONG
            entries[tag] = struct.unpack(endian + "I", value_bytes[:4])[0]
        pos += 12
    return entries


def _parse_tiff(data: bytes) -> dict[int, object]:
    if len(data) < 8:
        return {}
    byte_order = data[:2]
    if byte_order == b"II":
        endian = "<"
    elif byte_order == b"MM":
        endian = ">"
    else:
        return {}
    (magic,) = struct.unpack_from(endian + "H", data, 2)
    if magic != 42:
        return {}
    (ifd0_offset,) = struct.unpack_from(endian + "I", data, 4)
    tags = _read_ifd(data, ifd0_offset, endian)
    exif_offset = tags.get(_TAG_EXIF_IFD)
    if isinstance(exif_offset, int):
        tags.update(_read_ifd(data, exif_offset, endian))
    return tags


def read_exif(path: Path) -> dict[str, object]:
    """Return {'taken_at': datetime|None, 'make': str, 'model': str}."""
    result: dict[str, object] = {"taken_at": None, "make": "", "model": ""}
    try:
        with open(path, "rb") as fh:
            header = fh.read(2)
            if header != b"\xff\xd8":  # not a JPEG
                return result
            while True:
                marker = fh.read(2)
                if len(marker) < 2 or marker[0] != 0xFF:
                    return result
                if marker[1] in (0xD8, 0x01) or 0xD0 <= marker[1] <= 0xD7:
                    continue
                if marker[1] == 0xDA:  # start of scan: metadata is over
                    return result
                length_bytes = fh.read(2)
                if len(length_bytes) < 2:
                    return result
                (length,) = struct.unpack(">H", length_bytes)
                segment = fh.read(length - 2)
                if marker[1] == 0xE1 and segment.startswith(b"Exif\x00\x00"):
                    tags = _parse_tiff(segment[6:])
                    result["make"] = str(tags.get(_TAG_MAKE, "") or "")
                    result["model"] = str(tags.get(_TAG_MODEL, "") or "")
                    raw_date = tags.get(_TAG_DATETIME_ORIGINAL) or tags.get(_TAG_DATETIME)
                    if isinstance(raw_date, str) and raw_date:
                        try:
                            result["taken_at"] = datetime.strptime(
                                raw_date, "%Y:%m:%d %H:%M:%S"
                            )
                        except ValueError:
                            pass
                    return result
    except OSError:
        return result
