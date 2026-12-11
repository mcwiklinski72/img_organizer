#!/usr/bin/env python3
"""Move images into date-based folders using dates found in their filenames."""

import argparse
import datetime as dt
import errno
import os
import re
import shutil
import stat
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple


IMAGE_EXTENSIONS = {
    ".jpg",
    ".jpeg",
    ".png",
    ".heic",
    ".tif",
    ".tiff",
    ".webp",
}
DATE_PATTERN = re.compile(r"(?<!\d)(?:\d{4}-\d{2}-\d{2}|\d{8})(?!\d)")
PROGRESS_INTERVAL = 100


def display_path(path: Optional[os.PathLike]) -> str:
    if path is None:
        return "<unknown>"
    path_string = os.fsdecode(path)
    try:
        return os.path.relpath(path_string, os.getcwd())
    except ValueError:
        return path_string


def date_from_filename(filename: str) -> Tuple[Optional[dt.date], str]:
    """Return a unique valid date in a filename, or a reason it was not found."""
    candidates = DATE_PATTERN.findall(filename)
    if not candidates:
        return None, "no supported date found in filename"

    dates = set()
    invalid_candidates = []
    for candidate in candidates:
        try:
            if "-" in candidate:
                parsed = dt.date.fromisoformat(candidate)
            else:
                parsed = dt.date(
                    int(candidate[:4]), int(candidate[4:6]), int(candidate[6:8])
                )
            dates.add(parsed)
        except ValueError:
            invalid_candidates.append(candidate)

    if len(dates) > 1:
        return None, "multiple different dates found in filename"
    if invalid_candidates:
        return None, f"invalid date in filename: {', '.join(invalid_candidates)}"
    if dates:
        return next(iter(dates)), ""
    return None, "no supported date found in filename"


def _creator_separator_index(stem: str, creator: str) -> Optional[int]:
    creator_key = creator.casefold()
    for index, character in enumerate(stem):
        if character == "-" and stem[index + 1 :].casefold() == creator_key:
            return index
    return None


def _filename_without_creator(filename: str, creator: str) -> str:
    image_path = Path(filename)
    separator_index = _creator_separator_index(image_path.stem, creator)
    if separator_index is None:
        return filename
    return f"{image_path.stem[:separator_index]}{image_path.suffix}"


def _filename_with_creator(filename: str, creator: str) -> str:
    image_path = Path(filename)
    stem = image_path.stem
    if (
        stem.casefold() == creator.casefold()
        or _creator_separator_index(stem, creator) is not None
    ):
        return filename
    return f"{stem}-{creator}{image_path.suffix}"


def _parse_creator_name(value: str) -> str:
    if not value or value.isspace():
        raise argparse.ArgumentTypeError("creator name must not be empty")
    if any(ord(character) < 32 or character in '<>:"/\\|?*' for character in value):
        raise argparse.ArgumentTypeError(
            "creator name contains characters that cannot be used in a filename"
        )
    return value


def _parse_yes_no(value: str) -> bool:
    normalized = value.strip().casefold()
    if normalized == "yes":
        return True
    if normalized == "no":
        return False
    raise argparse.ArgumentTypeError("expected YES or NO")


def move_without_overwriting(source: Path, destination: Path) -> None:
    """Move a regular file without replacing an existing destination."""
    if os.name == "nt":
        _move_without_overwriting_windows(source, destination)
    else:
        _move_without_overwriting_linux(source, destination)


def _move_without_overwriting_windows(source: Path, destination: Path) -> None:
    _copy_without_overwriting(source, destination)


def _move_without_overwriting_linux(source: Path, destination: Path) -> None:
    try:
        os.link(source, destination, follow_symlinks=False)
    except FileExistsError:
        raise
    except OSError as link_error:
        # Use an exclusive copy when hard links are unavailable or cross filesystems.
        if link_error.errno not in (errno.EXDEV, errno.EPERM, errno.ENOTSUP):
            raise
        _copy_without_overwriting(source, destination)
    else:
        try:
            source.unlink()
        except OSError as unlink_error:
            try:
                destination.unlink()
            except OSError as cleanup_error:
                raise OSError(
                    f"{unlink_error}; could not remove destination link: {cleanup_error}"
                ) from unlink_error
            raise


def _copy_without_overwriting(source: Path, destination: Path) -> None:
    mode = stat.S_IMODE(source.stat().st_mode)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    descriptor = os.open(destination, flags, mode)
    try:
        with source.open("rb") as source_file, os.fdopen(
            descriptor, "wb"
        ) as destination_file:
            descriptor = -1
            shutil.copyfileobj(source_file, destination_file)
        shutil.copystat(source, destination, follow_symlinks=False)
        source.unlink()
    except OSError as error:
        if descriptor != -1:
            os.close(descriptor)
        try:
            destination.unlink()
        except FileNotFoundError:
            pass
        except OSError as cleanup_error:
            raise OSError(
                f"{error}; could not remove incomplete destination: {cleanup_error}"
            ) from error
        raise


def _files_have_same_content(first: Path, second: Path) -> bool:
    chunk_size = 1024 * 1024
    with first.open("rb") as first_file, second.open("rb") as second_file:
        while True:
            first_chunk = first_file.read(chunk_size)
            second_chunk = second_file.read(chunk_size)
            if first_chunk != second_chunk:
                return False
            if not first_chunk:
                return True


def _destination_matches_source(source: Path, destination: Path) -> Optional[bool]:
    try:
        destination_stat = destination.lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(destination_stat.st_mode):
        return None
    return _files_have_same_content(source, destination)


def is_within(path: Path, parent: Path) -> bool:
    try:
        path.relative_to(parent)
        return True
    except ValueError:
        return False


def _existing_date_directories(year_directory: Path, date_name: str) -> List[Path]:
    exact_directory = year_directory / date_name
    if exact_directory.is_dir():
        return [exact_directory]

    try:
        return sorted(
            (
                path
                for path in year_directory.iterdir()
                if path.name.startswith(f"{date_name} ")
                and path.is_dir()
                and not path.is_symlink()
            ),
            key=lambda path: path.name.casefold(),
        )
    except FileNotFoundError:
        return []


def run(
    source: Path,
    destination: Path,
    dry_run: bool,
    verbose: bool,
    creator_name: Optional[str] = None,
    remove_duplicated: bool = False,
) -> int:
    counts: Dict[str, int] = {
        "moved": 0,
        "would_move": 0,
        "unrecognized": 0,
        "skipped": 0,
        "duplicates": 0,
        "duplicates_removed": 0,
        "duplicates_to_remove": 0,
        "conflicts": 0,
        "errors": 0,
    }

    def report_walk_error(error: OSError) -> None:
        counts["errors"] += 1
        print(
            f"ERROR: Cannot scan '{display_path(error.filename)}': {error}",
            file=sys.stderr,
        )

    def report_existing_destinations(
        source_path: Path, target_paths: List[Path]
    ) -> None:
        existing_target_paths = [
            path for path in target_paths if os.path.lexists(path)
        ]
        try:
            matches = [
                _destination_matches_source(source_path, path)
                for path in existing_target_paths
            ]
        except OSError as error:
            counts["errors"] += 1
            print(
                f"ERROR: Cannot compare '{display_path(source_path)}' with "
                f"existing destination: {error}",
                file=sys.stderr,
            )
            return

        displayed_targets = ", ".join(
            f"'{display_path(path)}'" for path in existing_target_paths
        )
        if matches and all(match is True for match in matches):
            counts["duplicates"] += 1
            if not remove_duplicated:
                action = "source kept"
            elif dry_run:
                counts["duplicates_to_remove"] += 1
                action = "would remove source"
            else:
                try:
                    source_path.unlink()
                except OSError as error:
                    counts["errors"] += 1
                    print(
                        f"ERROR: Cannot remove duplicate "
                        f"'{display_path(source_path)}': {error}",
                        file=sys.stderr,
                    )
                    action = "source not removed"
                else:
                    counts["duplicates_removed"] += 1
                    action = "removed source"
            print(
                f"-d '{display_path(source_path)}' -> "
                f"{displayed_targets}: same name and content; {action}"
            )
        else:
            counts["conflicts"] += 1
            reasons = []
            if any(match is False for match in matches):
                reasons.append("same name but different content")
            if any(match is None for match in matches):
                reasons.append("destination unavailable or not a regular file")
            if not matches:
                reasons.append("destination disappeared before comparison")
            print(
                f"!c '{display_path(source_path)}' -> "
                f"{displayed_targets or '<unknown destination>'}: "
                f"{'; '.join(reasons)}"
            )

    def visit_files() -> None:
        date_directories: Dict[dt.date, List[Path]] = {}
        for root, directories, filenames in os.walk(
            source, topdown=True, followlinks=False, onerror=report_walk_error
        ):
            root_path = Path(root)
            directories[:] = [
                name
                for name in directories
                if not (root_path / name).is_symlink()
                and not (
                    destination_is_nested
                    and is_within((root_path / name).resolve(), destination)
                )
            ]

            for name in filenames:
                image_path = root_path / name
                try:
                    file_stat = image_path.lstat()
                except OSError as error:
                    counts["errors"] += 1
                    print(
                        f"ERROR: Cannot inspect '{display_path(image_path)}': {error}",
                        file=sys.stderr,
                    )
                    continue

                if not stat.S_ISREG(file_stat.st_mode):
                    continue
                if image_path.suffix.lower() not in IMAGE_EXTENSIONS:
                    counts["skipped"] += 1
                    if verbose:
                        print(f"SKIPPED (non-image): '{display_path(image_path)}'")
                    continue

                image_date, reason = date_from_filename(image_path.name)
                if image_date is None:
                    counts["unrecognized"] += 1
                    print(f"!! '{display_path(image_path)}': {reason}")
                    continue

                year_directory = destination / str(image_date.year)
                date_name = f"{image_date.month:02d}-{image_date.day:02d}"
                if image_date not in date_directories:
                    try:
                        date_directories[image_date] = _existing_date_directories(
                            year_directory, date_name
                        )
                    except OSError as error:
                        counts["errors"] += 1
                        print(
                            f"ERROR: Cannot inspect destination folders in "
                            f"'{display_path(year_directory)}': {error}",
                            file=sys.stderr,
                        )
                        continue

                matching_directories = date_directories[image_date]
                if len(matching_directories) > 1:
                    counts["errors"] += 1
                    names = ", ".join(
                        f"'{directory.name}'" for directory in matching_directories
                    )
                    print(
                        f"ERROR: Multiple destination folders match "
                        f"{image_date.isoformat()} in "
                        f"'{display_path(year_directory)}': {names}",
                        file=sys.stderr,
                    )
                    continue
                target_directory = (
                    matching_directories[0]
                    if matching_directories
                    else year_directory / date_name
                )
                target_names = [image_path.name]
                if creator_name is not None:
                    original_filename = _filename_without_creator(
                        image_path.name, creator_name
                    )
                    creator_filename = (
                        image_path.name
                        if original_filename != image_path.name
                        else _filename_with_creator(image_path.name, creator_name)
                    )
                    target_names = [original_filename]
                    if creator_filename not in target_names:
                        target_names.append(creator_filename)
                target_paths = [
                    target_directory / target_name for target_name in target_names
                ]
                existing_target_paths = [
                    path for path in target_paths if os.path.lexists(path)
                ]
                if existing_target_paths:
                    report_existing_destinations(image_path, existing_target_paths)
                    continue
                target_path = target_paths[-1]

                if dry_run:
                    counts["would_move"] += 1
                    print(
                        f"-- '{display_path(image_path)}' -> "
                        f"'{display_path(target_path)}'"
                    )
                    continue

                try:
                    target_directory.mkdir(parents=True, exist_ok=True)
                    move_without_overwriting(image_path, target_path)
                except FileExistsError:
                    report_existing_destinations(image_path, target_paths)
                except OSError as error:
                    counts["errors"] += 1
                    print(
                        f"ERROR: Cannot move '{display_path(image_path)}' to "
                        f"'{display_path(target_path)}': "
                        f"{error}",
                        file=sys.stderr,
                    )
                else:
                    counts["moved"] += 1
                    if counts["moved"] % PROGRESS_INTERVAL == 0:
                        print(f"-- progress: {counts['moved']} images moved")
                    if verbose:
                        print(
                            f"MOVED: '{display_path(image_path)}' -> "
                            f"'{display_path(target_path)}'"
                        )

    destination_is_nested = is_within(destination, source)
    visit_files()

    dry_run_status = "YES" if dry_run else "NO"
    print()
    print(f"Script summary (dry-run = {dry_run_status}):")
    if dry_run:
        print(f" - Would move: {counts['would_move']}")
    else:
        print(f" - Moved: {counts['moved']}")
    print(f" - Unrecognized: {counts['unrecognized']}")
    print(f" - Skipped (non-image): {counts['skipped']}")
    print(f" - Duplications: {counts['duplicates']}")
    if dry_run:
        if remove_duplicated:
            print(f" - Duplications to remove: {counts['duplicates_to_remove']}")
    else:
        print(f" - Duplications removed: {counts['duplicates_removed']}")
    print(f" - Conflicts: {counts['conflicts']}")
    print(f" - Errors: {counts['errors']}")

    return int(counts["conflicts"] > 0 or counts["errors"] > 0)


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Move images into YYYY/MM-DD folders based on dates in their filenames."
        )
    )
    parser.add_argument("SOURCE_DIR", type=Path, help="directory to scan recursively")
    parser.add_argument(
        "DESTINATION_DIR", type=Path, help="root directory for the organized images"
    )
    parser.add_argument(
        "--dry-run",
        nargs="?",
        const="YES",
        default=False,
        type=_parse_yes_no,
        metavar="YES|NO",
        help="show planned moves; if used without a value, YES is assumed",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="also list successful moves and skipped non-image files",
    )
    parser.add_argument(
        "--creator-name",
        metavar="CREATOR",
        type=_parse_creator_name,
        help="append CREATOR to image filenames unless it is already the final part",
    )
    parser.add_argument(
        "--remove-duplicated",
        action="store_true",
        help="remove source images when the destination has identical content",
    )
    args = parser.parse_args()

    if args.SOURCE_DIR.is_symlink():
        parser.error("SOURCE_DIR must not be a symbolic link")
    if args.DESTINATION_DIR.is_symlink():
        parser.error("DESTINATION_DIR must not be a symbolic link")

    try:
        args.SOURCE_DIR = args.SOURCE_DIR.resolve(strict=True)
    except OSError as error:
        parser.error(f"cannot access SOURCE_DIR: {error}")
    args.DESTINATION_DIR = args.DESTINATION_DIR.resolve()

    if not args.SOURCE_DIR.is_dir():
        parser.error("SOURCE_DIR must be an existing directory")
    if args.SOURCE_DIR == args.DESTINATION_DIR:
        parser.error("SOURCE_DIR and DESTINATION_DIR must be different")
    if args.DESTINATION_DIR.exists() and not args.DESTINATION_DIR.is_dir():
        parser.error("DESTINATION_DIR must be a directory")

    return args


def main() -> int:
    args = parse_arguments()
    return run(
        args.SOURCE_DIR,
        args.DESTINATION_DIR,
        args.dry_run,
        args.verbose,
        args.creator_name,
        args.remove_duplicated,
    )


if __name__ == "__main__":
    raise SystemExit(main())
