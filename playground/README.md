# Playground

This directory contains tiny text placeholders with image extensions. The
organizer sorts files by their names and extensions; it does not decode image
data, so these placeholders are enough to exercise its file-handling behavior.

From the repository root, preview the sample run with:

```text
python img-organizer.py playground/source playground/destination --dry-run --creator-name=joanna
```

The sample data demonstrates:

- an identical destination file (`2024-05-26-photo.jpg`), reported as a
  duplication;
- a same-name file with different content (`2024-05-26-conflict.jpg`), reported
  as a conflict;
- files that can be moved into the existing `2024/05-26 aux-name/` directory;
- an invalid date, a filename with no date, and a non-image file.

The sample conflict makes the script exit with status `1`, even in dry-run
mode. Remove `--dry-run` to perform the moves. Add `--remove-duplicated` to
preview removal of the identical source file, or omit `--dry-run` to actually
remove it.
