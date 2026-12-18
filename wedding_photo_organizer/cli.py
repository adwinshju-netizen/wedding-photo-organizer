"""Command-line interface for wedding-photo-organizer."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .core import apply_plan, find_duplicates, plan_copies, scan_photos


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="wedding-photo-organizer",
        description=(
            "Organize wedding/event photos into YYYY-MM-DD/camera folders "
            "using EXIF capture dates. Dry-run by default: nothing is "
            "copied until you pass --apply, and originals are never "
            "moved or deleted."
        ),
    )
    parser.add_argument("source", type=Path, help="folder containing photos")
    parser.add_argument(
        "-o", "--output", type=Path, default=Path("organized"),
        help="output folder (default: ./organized)",
    )
    parser.add_argument(
        "--apply", action="store_true",
        help="actually copy files (default is a dry-run preview)",
    )
    parser.add_argument(
        "--rename-prefix", metavar="PREFIX", default=None,
        help="rename copies sequentially per day, e.g. --rename-prefix wedding",
    )
    parser.add_argument(
        "--duplicates", action="store_true",
        help="report duplicate files (identical content) and skip copying extras",
    )
    parser.add_argument(
        "--no-recursive", action="store_true",
        help="only scan the top level of the source folder",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if not args.source.is_dir():
        print(f"error: source folder not found: {args.source}", file=sys.stderr)
        return 2

    photos = scan_photos(args.source, recursive=not args.no_recursive)
    if not photos:
        print(f"No photos found in {args.source}")
        return 0

    exif_count = sum(1 for p in photos if p.date_source == "exif")
    print(
        f"Found {len(photos)} photo(s) "
        f"({exif_count} with EXIF date, {len(photos) - exif_count} using file date)."
    )

    if args.duplicates:
        duplicates = find_duplicates(photos)
        if duplicates:
            print(f"\nDuplicate groups: {len(duplicates)}")
            for paths in duplicates.values():
                print("  identical files:")
                for path in paths:
                    print(f"    {path}")
        else:
            print("\nNo duplicates found.")

    plan = plan_copies(
        photos,
        args.output,
        rename_prefix=args.rename_prefix,
        skip_duplicates=args.duplicates,
    )
    print(f"\n{'Copying' if args.apply else 'Dry-run plan'} ({len(plan)} file(s)):")
    for item in plan:
        print(f"  {item.source}  ->  {item.destination}")

    if args.apply:
        copied = apply_plan(plan)
        print(f"\nCopied {copied} file(s) to {args.output}. Originals untouched.")
    else:
        print("\nNothing copied. Re-run with --apply to copy.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
