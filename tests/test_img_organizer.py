import importlib.util
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch


SCRIPT_PATH = Path(__file__).resolve().parents[1] / "img-organizer.py"
SPEC = importlib.util.spec_from_file_location("img_organizer", SCRIPT_PATH)
img_organizer = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(img_organizer)


class DateFromFilenameTests(unittest.TestCase):
    def test_parses_compact_and_separated_dates(self):
        self.assertEqual(
            img_organizer.date_from_filename("IMG_20261211_123456.jpg")[0],
            img_organizer.dt.date(2026, 12, 11),
        )
        self.assertEqual(
            img_organizer.date_from_filename("photo-2026-03-12.jpg")[0],
            img_organizer.dt.date(2026, 3, 12),
        )

    def test_rejects_invalid_and_ambiguous_dates(self):
        invalid, invalid_reason = img_organizer.date_from_filename("20240230.jpg")
        ambiguous, ambiguous_reason = img_organizer.date_from_filename(
            "2024-01-01_2024-01-02.jpg"
        )
        valid_and_invalid, mixed_reason = img_organizer.date_from_filename(
            "2024-01-01_20240230.jpg"
        )
        self.assertIsNone(invalid)
        self.assertIn("invalid date", invalid_reason)
        self.assertIsNone(ambiguous)
        self.assertIn("multiple different dates", ambiguous_reason)
        self.assertIsNone(valid_and_invalid)
        self.assertIn("invalid date", mixed_reason)


class ArgumentParsingTests(unittest.TestCase):
    def test_dry_run_defaults_to_yes_and_accepts_explicit_values(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            source = root / "source"
            destination = root / "destination"
            source.mkdir()

            cases = (
                ([], False),
                (["--dry-run"], True),
                (["--dry-run=YES"], True),
                (["--dry-run", "NO"], False),
                (["--dry-run=no"], False),
            )
            for option_arguments, expected in cases:
                with self.subTest(option_arguments=option_arguments):
                    argv = [
                        "img-organizer.py",
                        str(source),
                        str(destination),
                        *option_arguments,
                    ]
                    with patch.object(img_organizer.sys, "argv", argv):
                        args = img_organizer.parse_arguments()
                    self.assertIs(args.dry_run, expected)


class OrganizerTests(unittest.TestCase):
    def test_creator_name_checks_unmarked_name_when_source_is_already_tagged(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            source = root / "source"
            destination = root / "destination"
            source.mkdir()
            image = source / "2024-05-26-joanna.jpg"
            image.write_bytes(b"identical image content")
            date_directory = destination / "2024" / "05-26 aux-name"
            date_directory.mkdir(parents=True)
            original_target = date_directory / "2024-05-26.jpg"
            original_target.write_bytes(b"identical image content")

            output = StringIO()
            with redirect_stdout(output):
                result = img_organizer.run(
                    source,
                    destination,
                    False,
                    False,
                    creator_name="joanna",
                )

            self.assertEqual(result, 0)
            self.assertTrue(image.exists())
            self.assertTrue(original_target.exists())
            self.assertIn("-d ", output.getvalue())
            self.assertIn("same name and content", output.getvalue())

    def test_creator_name_checks_existing_original_filename(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            source = root / "source"
            destination = root / "destination"
            source.mkdir()
            image = source / "2026-03-12-photo.jpg"
            image.write_bytes(b"same content")
            date_directory = destination / "2026" / "03-12"
            date_directory.mkdir(parents=True)
            original_target = date_directory / image.name
            original_target.write_bytes(b"same content")

            output = StringIO()
            with redirect_stdout(output):
                result = img_organizer.run(
                    source,
                    destination,
                    False,
                    False,
                    creator_name="joanna",
                )

            self.assertEqual(result, 0)
            self.assertTrue(image.exists())
            self.assertTrue(original_target.exists())
            self.assertFalse((date_directory / "2026-03-12-photo-joanna.jpg").exists())
            self.assertIn("-d ", output.getvalue())

    def test_creator_name_conflict_on_either_candidate_prevents_duplicate_removal(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            source = root / "source"
            destination = root / "destination"
            source.mkdir()
            image = source / "2026-03-12-photo.jpg"
            image.write_bytes(b"same content")
            date_directory = destination / "2026" / "03-12"
            date_directory.mkdir(parents=True)
            (date_directory / image.name).write_bytes(b"same content")
            enhanced_target = date_directory / "2026-03-12-photo-joanna.jpg"
            enhanced_target.write_bytes(b"different content")

            output = StringIO()
            with redirect_stdout(output):
                result = img_organizer.run(
                    source,
                    destination,
                    False,
                    False,
                    creator_name="joanna",
                    remove_duplicated=True,
                )

            self.assertEqual(result, 1)
            self.assertTrue(image.exists())
            self.assertIn("!c ", output.getvalue())
            self.assertIn("same name but different content", output.getvalue())
            self.assertIn("2026-03-12-photo.jpg", output.getvalue())
            self.assertIn("2026-03-12-photo-joanna.jpg", output.getvalue())

    def test_reuses_unique_existing_suffixed_date_folder(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            source = root / "source"
            destination = root / "destination"
            source.mkdir()
            image = source / "2024-05-26-photo.jpg"
            image.write_bytes(b"photo")
            named_date_directory = destination / "2024" / "05-26 aux-name"
            named_date_directory.mkdir(parents=True)

            output = StringIO()
            with redirect_stdout(output):
                result = img_organizer.run(source, destination, False, False)

            self.assertEqual(result, 0)
            self.assertEqual(
                (named_date_directory / image.name).read_bytes(), b"photo"
            )
            self.assertFalse((destination / "2024" / "05-26").exists())

    def test_exact_date_folder_takes_precedence_over_suffixed_folder(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            source = root / "source"
            destination = root / "destination"
            source.mkdir()
            image = source / "2024-05-26-photo.jpg"
            image.write_bytes(b"photo")
            exact_directory = destination / "2024" / "05-26"
            named_date_directory = destination / "2024" / "05-26 aux-name"
            exact_directory.mkdir(parents=True)
            named_date_directory.mkdir()

            with redirect_stdout(StringIO()):
                result = img_organizer.run(source, destination, False, False)

            self.assertEqual(result, 0)
            self.assertTrue((exact_directory / image.name).exists())
            self.assertFalse((named_date_directory / image.name).exists())

    def test_ambiguous_suffixed_date_folders_report_error_without_moving(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            source = root / "source"
            destination = root / "destination"
            source.mkdir()
            image = source / "2024-05-26-photo.jpg"
            image.write_bytes(b"photo")
            year_directory = destination / "2024"
            (year_directory / "05-26 aux-name").mkdir(parents=True)
            (year_directory / "05-26 other-name").mkdir()

            error_output = StringIO()
            with redirect_stdout(StringIO()), redirect_stderr(error_output):
                result = img_organizer.run(source, destination, False, False)

            self.assertEqual(result, 1)
            self.assertTrue(image.exists())
            self.assertFalse((year_directory / "05-26").exists())
            self.assertIn("Multiple destination folders match", error_output.getvalue())

    def test_dry_run_uses_unique_existing_suffixed_date_folder(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            source = root / "source"
            destination = root / "destination"
            source.mkdir()
            image = source / "2024-05-26-photo.jpg"
            image.write_bytes(b"photo")
            named_date_directory = destination / "2024" / "05-26 aux-name"
            named_date_directory.mkdir(parents=True)

            output = StringIO()
            with redirect_stdout(output):
                result = img_organizer.run(source, destination, True, False)

            self.assertEqual(result, 0)
            self.assertIn(
                "2024/05-26 aux-name/2024-05-26-photo.jpg",
                output.getvalue().replace("\\", "/"),
            )
            self.assertTrue(image.exists())
            self.assertFalse((destination / "2024" / "05-26").exists())

    def test_identical_existing_destination_is_reported_as_duplication(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            source = root / "source"
            destination = root / "destination"
            source.mkdir()
            image = source / "2026-03-12-photo.jpg"
            image.write_bytes(b"identical image content")
            target = destination / "2026" / "03-12" / image.name
            target.parent.mkdir(parents=True)
            target.write_bytes(b"identical image content")

            output = StringIO()
            with redirect_stdout(output):
                result = img_organizer.run(source, destination, False, False)

            self.assertEqual(result, 0)
            self.assertTrue(image.exists())
            self.assertEqual(target.read_bytes(), b"identical image content")
            self.assertIn("-d ", output.getvalue())
            self.assertIn(" - Duplications: 1", output.getvalue())
            self.assertIn(" - Conflicts: 0", output.getvalue())

    def test_remove_duplicated_removes_and_logs_identical_source(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            source = root / "source"
            destination = root / "destination"
            source.mkdir()
            image = source / "2026-03-12-photo.jpg"
            image.write_bytes(b"identical image content")
            target = destination / "2026" / "03-12" / image.name
            target.parent.mkdir(parents=True)
            target.write_bytes(b"identical image content")

            output = StringIO()
            with redirect_stdout(output):
                result = img_organizer.run(
                    source, destination, False, False, remove_duplicated=True
                )

            self.assertEqual(result, 0)
            self.assertFalse(image.exists())
            self.assertTrue(target.exists())
            self.assertIn("-d ", output.getvalue())
            self.assertIn("removed source", output.getvalue())
            self.assertIn(" - Duplications removed: 1", output.getvalue())

    def test_remove_duplicated_dry_run_keeps_source_and_logs_planned_removal(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            source = root / "source"
            destination = root / "destination"
            source.mkdir()
            image = source / "2026-03-12-photo.jpg"
            image.write_bytes(b"identical image content")
            target = destination / "2026" / "03-12" / image.name
            target.parent.mkdir(parents=True)
            target.write_bytes(b"identical image content")

            output = StringIO()
            with redirect_stdout(output):
                result = img_organizer.run(
                    source,
                    destination,
                    True,
                    False,
                    remove_duplicated=True,
                )

            self.assertEqual(result, 0)
            self.assertTrue(image.exists())
            self.assertTrue(target.exists())
            self.assertIn("would remove source", output.getvalue())
            self.assertIn(" - Duplications to remove: 1", output.getvalue())
            self.assertNotIn(" - Moved:", output.getvalue())
            self.assertNotIn(" - Duplications removed:", output.getvalue())

    def test_creator_name_is_added_before_extension_and_not_duplicated(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            source = root / "source"
            destination = root / "destination"
            source.mkdir()
            (source / "2026-03-12-photo.jpg").write_bytes(b"photo")
            (source / "2026-03-12-other-CREATOR.JPG").write_bytes(b"already tagged")

            output = StringIO()
            with redirect_stdout(output):
                result = img_organizer.run(
                    source,
                    destination,
                    False,
                    False,
                    creator_name="creator",
                )

            self.assertEqual(result, 0)
            target_directory = destination / "2026" / "03-12"
            self.assertEqual(
                (target_directory / "2026-03-12-photo-creator.jpg").read_bytes(),
                b"photo",
            )
            self.assertEqual(
                (target_directory / "2026-03-12-other-CREATOR.JPG").read_bytes(),
                b"already tagged",
            )

    def test_creator_name_is_included_in_dry_run_target(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            source = root / "source"
            destination = root / "destination"
            source.mkdir()
            image = source / "20260312-photo.png"
            image.write_bytes(b"photo")

            output = StringIO()
            with redirect_stdout(output):
                result = img_organizer.run(
                    source,
                    destination,
                    True,
                    False,
                    creator_name="creator",
                )

            self.assertEqual(result, 0)
            self.assertIn(
                "2026/03-12/20260312-photo-creator.png",
                output.getvalue().replace("\\", "/"),
            )
            self.assertTrue(image.exists())
            self.assertFalse(destination.exists())

    def test_reports_progress_after_each_100_successful_moves(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            source = root / "source"
            destination = root / "destination"
            source.mkdir()
            for index in range(201):
                (source / f"2026-03-12-{index}.jpg").write_bytes(b"image")

            output = StringIO()
            with redirect_stdout(output):
                result = img_organizer.run(source, destination, False, False)

            self.assertEqual(result, 0)
            self.assertEqual(output.getvalue().count("-- progress:"), 2)
            self.assertIn("-- progress: 100 images moved", output.getvalue())
            self.assertIn("-- progress: 200 images moved", output.getvalue())
            self.assertIn(" - Moved: 201", output.getvalue())

    def test_move_uses_windows_copy_without_attempting_a_hard_link(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            source = root / "source.jpg"
            destination = root / "destination.jpg"
            source.write_bytes(b"image data")

            with patch.object(img_organizer.os, "name", "nt"), patch.object(
                img_organizer.os,
                "link",
                side_effect=AssertionError("Windows must not attempt a hard link"),
            ):
                img_organizer.move_without_overwriting(source, destination)

            self.assertFalse(source.exists())
            self.assertEqual(destination.read_bytes(), b"image data")

    def test_move_dispatches_to_the_platform_implementation(self):
        source = Path("source.jpg")
        destination = Path("destination.jpg")
        implementations = (
            (
                "nt",
                "_move_without_overwriting_windows",
                "_move_without_overwriting_linux",
            ),
            (
                "posix",
                "_move_without_overwriting_linux",
                "_move_without_overwriting_windows",
            ),
        )

        for os_name, selected_name, other_name in implementations:
            with self.subTest(os_name=os_name):
                with patch.object(img_organizer.os, "name", os_name), patch.object(
                    img_organizer, selected_name
                ) as selected, patch.object(img_organizer, other_name) as other:
                    img_organizer.move_without_overwriting(source, destination)

                selected.assert_called_once_with(source, destination)
                other.assert_not_called()

    def test_moves_images_reports_unrecognized_and_preserves_conflicts(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            source = root / "source"
            destination = root / "destination"
            source.mkdir()

            movable = source / "2026-03-12-trip.JPG"
            movable.write_text("movable")
            conflict = source / "IMG_20261211_123456.jpg"
            conflict.write_text("source copy")
            conflict_target = destination / "2026" / "12-11" / conflict.name
            conflict_target.parent.mkdir(parents=True)
            conflict_target.write_text("existing copy")
            invalid = source / "20240230.jpg"
            invalid.write_text("invalid date")
            ambiguous = source / "2024-01-01_2024-01-02.jpg"
            ambiguous.write_text("ambiguous date")
            (source / "notes.txt").write_text("not an image")

            output = StringIO()
            with redirect_stdout(output):
                result = img_organizer.run(
                    source, destination, False, False, remove_duplicated=True
                )

            self.assertEqual(result, 1)
            self.assertEqual(
                (destination / "2026" / "03-12" / movable.name).read_text(),
                "movable",
            )
            self.assertTrue(conflict.exists())
            self.assertEqual(conflict.read_text(), "source copy")
            self.assertEqual(conflict_target.read_text(), "existing copy")
            self.assertTrue(invalid.exists())
            self.assertTrue(ambiguous.exists())
            self.assertIn("Moved: 1", output.getvalue())
            self.assertIn("Unrecognized: 2", output.getvalue())
            self.assertIn("Skipped (non-image): 1", output.getvalue())
            self.assertIn("!c ", output.getvalue())
            self.assertIn("different content", output.getvalue())
            self.assertIn("Script summary (dry-run = NO):", output.getvalue())
            self.assertIn("Conflicts: 1", output.getvalue())

    def test_dry_run_does_not_create_destination_or_move_files(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            source = root / "source"
            destination = root / "destination"
            source.mkdir()
            image = source / "20260312.jpg"
            image.write_text("image")

            output = StringIO()
            with redirect_stdout(output):
                result = img_organizer.run(source, destination, True, False)

            self.assertEqual(result, 0)
            self.assertTrue(image.exists())
            self.assertFalse(destination.exists())
            self.assertIn("-- '", output.getvalue())
            self.assertIn("Script summary (dry-run = YES):", output.getvalue())
            self.assertIn("Would move: 1", output.getvalue())
            self.assertNotIn(" - Moved:", output.getvalue())
            self.assertNotIn(" - Duplications removed:", output.getvalue())
            self.assertNotIn(f"'{source.resolve()}", output.getvalue())
            self.assertNotIn(f"'{destination.resolve()}", output.getvalue())

    def test_nested_destination_is_not_scanned(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            source = root / "source"
            destination = source / "organized"
            nested_image = destination / "2026" / "03-12" / "20260312.jpg"
            nested_image.parent.mkdir(parents=True)
            nested_image.write_text("already organized")

            output = StringIO()
            with redirect_stdout(output):
                result = img_organizer.run(source, destination, False, False)

            self.assertEqual(result, 0)
            self.assertTrue(nested_image.exists())
            self.assertIn("Moved: 0", output.getvalue())
            self.assertIn("Unrecognized: 0", output.getvalue())


if __name__ == "__main__":
    unittest.main()
