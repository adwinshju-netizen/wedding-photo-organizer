"""Tests using synthetic JPEGs with hand-built EXIF (stdlib only)."""

import os
import struct
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from wedding_photo_organizer import (
    apply_plan,
    find_duplicates,
    plan_copies,
    read_exif,
    scan_photos,
)
from wedding_photo_organizer.cli import main


def make_jpeg_with_exif(make: str, model: str, taken: str) -> bytes:
    """Build a minimal JPEG containing an EXIF APP1 segment."""
    # TIFF layout (little-endian):
    # header 8 | IFD0 (3 entries: Make, Model, ExifIFD ptr) | ExifIFD (1 entry) | strings
    strings = b""
    string_offsets = {}

    def add_string(text: str) -> int:
        nonlocal strings
        offset = 8 + (2 + 3 * 12 + 4) + (2 + 1 * 12 + 4) + len(strings)
        string_offsets[text] = offset
        strings += text.encode() + b"\x00"
        return offset

    make_off = add_string(make)
    model_off = add_string(model)
    date_off = add_string(taken)
    exif_ifd_offset = 8 + (2 + 3 * 12 + 4)

    def entry(tag, typ, count, value):
        return struct.pack("<HHII", tag, typ, count, value)

    tiff = b"II" + struct.pack("<HI", 42, 8)
    tiff += struct.pack("<H", 3)
    tiff += entry(0x010F, 2, len(make) + 1, make_off)
    tiff += entry(0x0110, 2, len(model) + 1, model_off)
    tiff += entry(0x8769, 4, 1, exif_ifd_offset)
    tiff += struct.pack("<I", 0)
    tiff += struct.pack("<H", 1)
    tiff += entry(0x9003, 2, len(taken) + 1, date_off)
    tiff += struct.pack("<I", 0)
    tiff += strings

    app1_payload = b"Exif\x00\x00" + tiff
    app1 = b"\xff\xe1" + struct.pack(">H", len(app1_payload) + 2) + app1_payload
    return b"\xff\xd8" + app1 + b"\xff\xd9"


class OrganizerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.src = Path(self.tmp.name) / "raw"
        self.src.mkdir()
        self.out = Path(self.tmp.name) / "organized"

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, name: str, data: bytes, mtime: datetime | None = None) -> Path:
        path = self.src / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        if mtime:
            ts = mtime.timestamp()
            os.utime(path, (ts, ts))
        return path

    def test_read_exif_date_and_camera(self):
        path = self.write(
            "IMG_1.jpg",
            make_jpeg_with_exif("Canon", "Canon EOS R6", "2026:12:05 10:30:00"),
        )
        exif = read_exif(path)
        self.assertEqual(exif["taken_at"], datetime(2026, 12, 5, 10, 30))
        self.assertEqual(exif["make"], "Canon")
        self.assertEqual(exif["model"], "Canon EOS R6")

    def test_read_exif_non_jpeg_returns_empty(self):
        path = self.write("note.png", b"not really a png")
        exif = read_exif(path)
        self.assertIsNone(exif["taken_at"])

    def test_scan_uses_exif_then_mtime_fallback(self):
        self.write("a.jpg", make_jpeg_with_exif("Sony", "ILCE-7M4", "2026:12:05 09:00:00"))
        self.write("b.jpg", b"\xff\xd8\xff\xd9", mtime=datetime(2026, 12, 6, 12, 0))
        self.write("ignore.txt", b"hello")
        photos = scan_photos(self.src)
        self.assertEqual(len(photos), 2)
        self.assertEqual(photos[0].date_source, "exif")
        self.assertEqual(photos[0].camera, "Sony-ILCE-7M4")
        self.assertEqual(photos[1].date_source, "mtime")
        self.assertEqual(photos[1].camera, "unknown-camera")

    def test_plan_groups_by_day_and_camera(self):
        self.write("a.jpg", make_jpeg_with_exif("Canon", "Canon EOS R6", "2026:12:05 09:00:00"))
        self.write("b.jpg", make_jpeg_with_exif("Canon", "Canon EOS R6", "2026:12:06 09:00:00"))
        plan = plan_copies(scan_photos(self.src), self.out)
        destinations = [str(p.destination.relative_to(self.out)) for p in plan]
        self.assertEqual(
            destinations,
            ["2026-12-05/Canon-EOS-R6/a.jpg", "2026-12-06/Canon-EOS-R6/b.jpg"],
        )

    def test_rename_prefix_sequential_per_day(self):
        self.write("x.jpg", make_jpeg_with_exif("Nikon", "Z6", "2026:12:05 09:00:00"))
        self.write("y.jpg", make_jpeg_with_exif("Nikon", "Z6", "2026:12:05 10:00:00"))
        plan = plan_copies(scan_photos(self.src), self.out, rename_prefix="wedding")
        names = [p.destination.name for p in plan]
        self.assertEqual(names, ["wedding-0001.jpg", "wedding-0002.jpg"])

    def test_find_duplicates_by_content(self):
        data = make_jpeg_with_exif("Canon", "EOS R6", "2026:12:05 09:00:00")
        self.write("a.jpg", data)
        self.write("copy-of-a.jpg", data)
        self.write("different.jpg", make_jpeg_with_exif("Canon", "EOS R6", "2026:12:05 11:00:00"))
        duplicates = find_duplicates(scan_photos(self.src))
        self.assertEqual(len(duplicates), 1)
        self.assertEqual(len(next(iter(duplicates.values()))), 2)

    def test_apply_copies_and_keeps_originals(self):
        original = self.write(
            "a.jpg", make_jpeg_with_exif("Canon", "EOS R6", "2026:12:05 09:00:00")
        )
        plan = plan_copies(scan_photos(self.src), self.out)
        self.assertEqual(apply_plan(plan), 1)
        self.assertTrue(original.exists())
        self.assertTrue((self.out / "2026-12-05" / "Canon-EOS-R6" / "a.jpg").exists())

    def test_name_clash_gets_suffix(self):
        self.write("sub1/a.jpg", make_jpeg_with_exif("Canon", "EOS R6", "2026:12:05 09:00:00"))
        self.write("sub2/a.jpg", make_jpeg_with_exif("Canon", "EOS R6", "2026:12:05 10:00:00"))
        plan = plan_copies(scan_photos(self.src), self.out)
        names = sorted(p.destination.name for p in plan)
        self.assertEqual(names, ["a-2.jpg", "a.jpg"])

    def test_cli_dry_run_copies_nothing(self):
        self.write("a.jpg", make_jpeg_with_exif("Canon", "EOS R6", "2026:12:05 09:00:00"))
        code = main([str(self.src), "-o", str(self.out)])
        self.assertEqual(code, 0)
        self.assertFalse(self.out.exists())

    def test_cli_apply(self):
        self.write("a.jpg", make_jpeg_with_exif("Canon", "EOS R6", "2026:12:05 09:00:00"))
        code = main([str(self.src), "-o", str(self.out), "--apply"])
        self.assertEqual(code, 0)
        self.assertTrue((self.out / "2026-12-05" / "Canon-EOS-R6" / "a.jpg").exists())

    def test_cli_missing_source(self):
        self.assertEqual(main([str(self.src / "nope")]), 2)


if __name__ == "__main__":
    unittest.main()
