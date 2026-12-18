# wedding-photo-organizer

A small, dependency-free Python CLI that organizes wedding and event
photos into tidy date/camera folders — built by a wedding photographer
who got tired of sorting two memory cards and a phone dump by hand
after every shoot.

It reads each photo's EXIF capture date and camera model (with a
built-in standard-library EXIF parser, no Pillow required), falls back
to the file's modification date when EXIF is missing, and **copies**
files into:

```
organized/
  2026-12-05/
    Canon-EOS-R6/
      IMG_4021.jpg
      IMG_4022.jpg
    Sony-ILCE-7M4/
      DSC00117.jpg
  2026-12-06/
    unknown-camera/
      phone-photo.jpg
```

## Safety first

- **Dry-run by default.** Nothing is copied until you pass `--apply`.
- **Originals are never moved or deleted.** Files are only copied.
- Name clashes get a numeric suffix (`IMG_4021-2.jpg`), never an overwrite.

## Install

Python 3.10+, no dependencies.

```bash
git clone https://github.com/adwinshju-netizen/wedding-photo-organizer.git
cd wedding-photo-organizer
python3 -m wedding_photo_organizer --help
```

Or install it as a command:

```bash
pip install .
wedding-photo-organizer --help
```

## Usage

Preview the plan (dry-run):

```bash
python3 -m wedding_photo_organizer ~/Pictures/wedding-raw -o ~/Pictures/organized
```

Actually copy:

```bash
python3 -m wedding_photo_organizer ~/Pictures/wedding-raw -o ~/Pictures/organized --apply
```

Rename sequentially per day (great for client delivery):

```bash
python3 -m wedding_photo_organizer ~/Pictures/wedding-raw --rename-prefix wedding --apply
# -> organized/2026-12-05/Canon-EOS-R6/wedding-0001.jpg, wedding-0002.jpg, ...
```

Find duplicates (identical file content, e.g. the same card copied
twice) and skip copying the extras:

```bash
python3 -m wedding_photo_organizer ~/Pictures/wedding-raw --duplicates --apply
```

Only scan the top level of a folder:

```bash
python3 -m wedding_photo_organizer ~/Pictures/wedding-raw --no-recursive
```

## Example output

```
$ python3 -m wedding_photo_organizer ./raw -o ./organized --duplicates
Found 4 photo(s) (3 with EXIF date, 1 using file date).

Duplicate groups: 1
  identical files:
    raw/IMG_4021.jpg
    raw/card2/IMG_4021.jpg

Dry-run plan (3 file(s)):
  raw/IMG_4021.jpg  ->  organized/2026-12-05/Canon-EOS-R6/IMG_4021.jpg
  raw/DSC00117.jpg  ->  organized/2026-12-05/Sony-ILCE-7M4/DSC00117.jpg
  raw/phone.jpg     ->  organized/2026-12-06/unknown-camera/phone.jpg

Nothing copied. Re-run with --apply to copy.
```

## Supported files

JPEG (with EXIF), PNG, HEIC/HEIF, WebP, and common RAW formats
(CR2/CR3, NEF, ARW, DNG, RAF, ORF). Non-JPEG files use their file
modification date and land in `unknown-camera` unless EXIF is present.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

Tests build synthetic JPEGs with hand-crafted EXIF, so they run
anywhere with only the standard library.

## Licence

MIT — see [LICENSE](LICENSE).
