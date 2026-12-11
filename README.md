# Image Organizer

## Overview

The `img-organizer.py` sorts images from a source directory and its subdirectories.
It reads dates from filenames and moves recognized images into the destination
directory using this folder structure:

```text
DESTINATION_DIR/YYYY/MM-DD/
```

If `DESTINATION_DIR/YYYY/` already contains a uniquely matching directory such
as `MM-DD aux-name/`, the script reuses it instead of creating `MM-DD/`. An
existing exact `MM-DD/` directory takes precedence. If multiple suffixed
directories match the same date, the script reports an error and leaves the
image in place.

For example, an image '20260312-image-name.jpg' is moved to:

```text
DESTINATION_DIR/2026/03-12/image-name.jpg
```

The original filename is preserved. The script does not read EXIF metadata or
filesystem timestamps.

## Playground

Try the script with the sample files in the [playground](playground/README.md).
Its README includes a dry-run command and describes the test cases.

## Requirements

- Python 3.8 or newer
- No third-party packages required

## Supported files and date formats

Supported image extensions are `.jpg`, `.jpeg`, `.png`, `.heic`, `.tif`,
`.tiff`, and `.webp` (case-insensitive).

Dates are recognized in `YYYY-MM-DD` and `YYYYMMDD` formats anywhere in the
filename. For example:

```text
2026-03-12-trip.jpg
IMG_20260312_120000.jpg
```

An image is left in place and reported as unrecognized if its filename has no
supported date, contains an invalid date, or contains multiple different valid
dates.

## Usage

```text
python3 img-organizer.py SOURCE_DIR DESTINATION_DIR [--dry-run] [--verbose] [--creator-name CREATOR] [--remove-duplicated]
```

### Examples

```bash
python3 img-organizer.py "pic-origs/" "ig/" --dry-run
python3 img-organizer.py "pic-origs/" "ig/"
python3 img-organizer.py "pic-origs/" "ig/" --creator-name=joanna --dry-run
python3 img-organizer.py "pic-origs/" "ig/" --remove-duplicated
```

Arguments and options:

- `SOURCE_DIR` — source directory, scanned recursively
- `DESTINATION_DIR` — destination root for organized images
- `--dry-run` — show planned moves without moving files or creating folders
- `--verbose` — also list successful moves and skipped non-image files
- `--creator-name=CREATOR` — append `-CREATOR` before the extension of each
  destination filename
- `--remove-duplicated` — remove the source file when the destination has the
  same name and identical content
- `--help` — show command-line help

## Behavior

- If the destination directory is inside the source directory, it is excluded
  from scanning.
- For each date, an existing exact `MM-DD/` folder is preferred. If none exists,
  a unique existing `MM-DD .../` folder is reused; if several match, the script
  reports an error instead of choosing one.
- Symbolic links and non-regular files are skipped.
- Files with unsupported extensions are not moved.
- Unrecognized images remain in their original locations. Their paths and
  reasons are printed with the `!! ` prefix.
- In dry-run mode, planned moves are printed with the `-- ` prefix.
- Existing destination files are never overwritten. If the destination has the
  same name and content, it is reported as `DUPLICATION`; if the name matches
  but the content differs, it is reported as `CONFLICT`. Conflicts always leave
  the source in place. Duplications leave the source in place unless
  `--remove-duplicated` is used.
- With `--remove-duplicated`, identical source files are removed and each
  removal is logged. When combined with `--dry-run`, the script reports planned
  removals without deleting files.
- When `--creator-name` is used, the creator name is added to the
  destination filename (for example, `photo.jpg` becomes `photo-joanna.jpg`).
  If the name already ends in `-CREATOR`, it is not added again. The script
  checks both the original and creator-suffixed destination names before
  moving. Dry-run output shows the resulting filename without changing files.
- A progress message is printed after every 100 successful moves.
- On Windows, files are moved by copying to the destination and then removing
  the source. On Linux, the script uses a hard link when possible and falls
  back to copying when hard links are unavailable.
- Reported paths are relative to the current working directory when possible.

## Report and exit codes

At the end, the script prints counts of moved, unrecognized, skipped, and
duplicate files, conflicts, and errors. Duplications and conflicts are reported
with details.

Exit codes:

- `0` — completed without conflicts or errors (duplicates are informational)
- `1` — a conflict or a scanning/moving error occurred
- `2` — invalid arguments or input paths
