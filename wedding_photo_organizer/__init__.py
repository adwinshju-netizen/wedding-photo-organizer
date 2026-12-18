"""wedding-photo-organizer: organize event photos by date and camera."""

from .core import (
    Photo,
    PlannedCopy,
    apply_plan,
    find_duplicates,
    plan_copies,
    scan_photos,
)
from .exif import read_exif

__version__ = "0.1.0"
__all__ = [
    "Photo",
    "PlannedCopy",
    "apply_plan",
    "find_duplicates",
    "plan_copies",
    "read_exif",
    "scan_photos",
]
