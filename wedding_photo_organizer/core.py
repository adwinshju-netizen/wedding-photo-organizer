"""Core logic: scan, plan, duplicate detection, and safe copying."""

from __future__ import annotations

import hashlib
import re
import shutil
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from .exif import read_exif

PHOTO_EXTENSIONS = {
    ".jpg", ".jpeg", ".png", ".heic", ".heif", ".webp",
    ".cr2", ".cr3", ".nef", ".arw", ".dng", ".raf", ".orf",
}


@dataclass
class Photo:
    path: Path
    taken_at: datetime
    camera: str
    date_source: str  # "exif" or "mtime"


@dataclass
class PlannedCopy:
    source: Path
    destination: Path


def _camera_name(make: str, model: str) -> str:
    name = " ".join(part for part in (make, model) if part).strip()
    # Avoid "Canon Canon EOS R6" style duplication.
    if make and model.lower().startswith(make.lower()):
        name = model
    name = re.sub(r"[^A-Za-z0-9 _.-]+", "", name).strip()
    name = re.sub(r"\s+", "-", name)
    return name or "unknown-camera"


def scan_photos(folder: Path, recursive: bool = True) -> list[Photo]:
    """Find photo files under *folder* with date/camera metadata."""
    pattern = "**/*" if recursive else "*"
    photos: list[Photo] = []
    for path in sorted(folder.glob(pattern)):
        if not path.is_file() or path.suffix.lower() not in PHOTO_EXTENSIONS:
            continue
        exif = read_exif(path)
        taken_at = exif["taken_at"]
        if isinstance(taken_at, datetime):
            source = "exif"
        else:
            taken_at = datetime.fromtimestamp(path.stat().st_mtime)
            source = "mtime"
        photos.append(
            Photo(
                path=path,
                taken_at=taken_at,
                camera=_camera_name(str(exif["make"]), str(exif["model"])),
                date_source=source,
            )
        )
    photos.sort(key=lambda p: (p.taken_at, p.path.name))
    return photos


def file_hash(path: Path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        while chunk := fh.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


def find_duplicates(photos: list[Photo]) -> dict[str, list[Path]]:
    """Group photos with identical content. Only groups of 2+ are returned."""
    by_size: dict[int, list[Photo]] = defaultdict(list)
    for photo in photos:
        by_size[photo.path.stat().st_size].append(photo)
    by_hash: dict[str, list[Path]] = defaultdict(list)
    for same_size in by_size.values():
        if len(same_size) < 2:
            continue
        for photo in same_size:
            by_hash[file_hash(photo.path)].append(photo.path)
    return {h: paths for h, paths in by_hash.items() if len(paths) > 1}


def plan_copies(
    photos: list[Photo],
    output: Path,
    rename_prefix: str | None = None,
    skip_duplicates: bool = False,
) -> list[PlannedCopy]:
    """Plan destination paths: output/YYYY-MM-DD/<camera>/<filename>.

    With rename_prefix, files are numbered sequentially per day in
    capture-time order, e.g. ``wedding-0001.jpg``. Name clashes get a
    numeric suffix. Nothing is written here.
    """
    seen_hashes: set[str] = set()
    used_destinations: set[Path] = set()
    counters: dict[str, int] = defaultdict(int)
    plan: list[PlannedCopy] = []
    for photo in photos:
        if skip_duplicates:
            digest = file_hash(photo.path)
            if digest in seen_hashes:
                continue
            seen_hashes.add(digest)
        day = photo.taken_at.strftime("%Y-%m-%d")
        folder = output / day / photo.camera
        if rename_prefix:
            counters[day] += 1
            filename = f"{rename_prefix}-{counters[day]:04d}{photo.path.suffix.lower()}"
        else:
            filename = photo.path.name
        destination = folder / filename
        stem, suffix = destination.stem, destination.suffix
        counter = 2
        while destination in used_destinations or destination.exists():
            destination = folder / f"{stem}-{counter}{suffix}"
            counter += 1
        used_destinations.add(destination)
        plan.append(PlannedCopy(source=photo.path, destination=destination))
    return plan


def apply_plan(plan: list[PlannedCopy]) -> int:
    """Copy files according to *plan*. Originals are never touched."""
    copied = 0
    for item in plan:
        item.destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(item.source, item.destination)
        copied += 1
    return copied
