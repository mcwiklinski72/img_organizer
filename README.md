# Image Organizer

## Table of contents

1. [Overview](#1-overview)
2. [Playground](#2-playground)
3. [Requirements](#3-requirements)
4. [Supported files and date formats](#4-supported-files-and-date-formats)
5. [Usage](#5-usage)
   - [5.1 Examples](#51-examples)
6. [Behavior](#6-behavior)
7. [Report and exit codes](#7-report-and-exit-codes)
   - [7.1 Output prefixes](#71-output-prefixes)
   - [7.2 Summary](#72-summary)
   - [7.3 Exit codes](#73-exit-codes)

## 1. Overview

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

## 2. Playground

Try the script with the sample files in the [playground](playground/README.md).
Its README includes a dry-run command and describes the test cases.

## 3. Requirements

- Python 3.8 or newer
- No third-party packages required

## 4. Supported files and date formats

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

## 5. Usage

```text
python3 img-organizer.py SOURCE_DIR DESTINATION_DIR [--dry-run [YES|NO]] [--verbose] [--creator-name CREATOR] [--remove-duplicated]
```

### 5.1 Examples

```bash
python3 img-organizer.py "pic-origs/" "ig/" --dry-run
python3 img-organizer.py "pic-origs/" "ig/"
python3 img-organizer.py "pic-origs/" "ig/" --creator-name=joanna --dry-run
python3 img-organizer.py "pic-origs/" "ig/" --remove-duplicated
```

Arguments and options:

- `SOURCE_DIR` — source directory, scanned recursively
- `DESTINATION_DIR` — destination root for organized images
- `--dry-run [YES|NO]` — show planned moves without moving files or creating
  folders; if used without a value, `YES` is assumed. `NO` disables dry-run.
- `--verbose` — also list successful moves and skipped non-image files
- `--creator-name=CREATOR` — append `-CREATOR` before the extension of each
  destination filename
- `--remove-duplicated` — remove the source file when the destination has the
  same name and identical content
- `--help` — show command-line help

## 6. Behavior

- If the destination directory is inside the source directory, it is excluded
  from scanning.
- For each date, an existing exact `MM-DD/` folder is preferred. If none exists,
  a unique existing `MM-DD .../` folder is reused; if several match, the script
  reports an error instead of choosing one.
- Symbolic links and non-regular files are skipped.
- Files with unsupported extensions are not moved.
- Unrecognized images remain in their original locations. Their paths and
  reasons are printed with the `!!` prefix.
- In dry-run mode, planned moves are printed with the `--` prefix.
- Existing destination files are never overwritten. If the destination has the
  same name and content, it is reported with the `-d` prefix; if the name
  matches but the content differs, it is reported with the `!c` prefix.
  Conflicts leave the source in place. Duplications leave the source in place
  unless `--remove-duplicated` is used.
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

## 7. Report and exit codes

### 7.1 Output prefixes

- `!!` — the image date was unrecognized from the filename; the image stays in
  the source.
- `--` — a move planned during dry-run; no file is moved. `-- progress:`
  reports progress after every 100 successful moves.
- `-d` — the destination has the same name and content; reported as a
  duplication.
- `!c` — a same-name destination conflicts because its content differs or it
  is unavailable/not a regular file.
- `ERROR:` — an error prevented scanning, comparing, moving, or removing a file;
  errors are written to stderr.
- `MOVED:` — a successful move, printed only with `--verbose`.
- `SKIPPED (non-image):` — a skipped non-image file, printed only with
  `--verbose`.

### 7.2 Summary

At the end, the script prints counts of unrecognized, skipped, and duplicate
files, conflicts, and errors. `dry-run = YES` shows planned moves instead of
completed moves and omits actual duplicate removals. When
`--remove-duplicated` is also set, it shows how many duplicates would be
removed. `dry-run = NO` shows completed moves and actual duplicate removals.

Example dry-run summary (assumes `--remove-duplicated` is set):

```text
Script summary (dry-run = YES):
 - Would move: 3
 - Unrecognized: 2
 - Skipped (non-image): 1
 - Duplications: 1
 - Duplications to remove: 1
 - Conflicts: 0
 - Errors: 0
```

Example normal-run summary (assumes the duplicate was removed):

```text
Script summary (dry-run = NO):
 - Moved: 3
 - Unrecognized: 2
 - Skipped (non-image): 1
 - Duplications: 1
 - Duplications removed: 1
 - Conflicts: 0
 - Errors: 0
```

### 7.3 Exit codes

- `0` — completed without conflicts or errors (duplicates are informational)
- `1` — a conflict or a scanning/moving error occurred
- `2` — invalid arguments or input paths
