import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import DupeFindermultiprocess as finder


class FolderTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.source = Path(temp.name) / "input[1]"
        self.target = Path(temp.name) / "output"
        self.source.mkdir()
        self.target.mkdir()

    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, finder.__file__, *map(str, args)],
            capture_output=True, text=True, timeout=15,
        )

    def test_missing_argument_shows_usage(self):
        result = self.run_cli(self.source)
        self.assertEqual(result.returncode, 2)
        self.assertIn("usage", result.stderr.lower())

    def test_invalid_folders_fail_before_starting_workers(self):
        file = self.source / "file.txt"
        file.write_text("content")
        for src, dst in [("", self.target), (self.source, ""), (file, self.target),
                         (self.source, self.target / "missing"), (self.source, self.source)]:
            with self.subTest(src=src, dst=dst):
                result = self.run_cli(src, dst, 1)
                self.assertEqual(result.returncode, 1)
                self.assertNotIn("Traceback", result.stderr)
                self.assertIn("Error", result.stderr)

    def test_read_failure_is_reported(self):
        with self.assertRaises(FileNotFoundError):
            finder.generate_file_md5(self.source / "missing")

    @unittest.skipUnless(os.name == "posix", "requires POSIX permissions")
    def test_unreadable_file_aborts_before_moving_duplicates(self):
        for name in ("a.txt", "b.txt", "c.txt"):
            (self.source / name).write_text("same")
        unreadable = self.source / "c.txt"
        unreadable.chmod(0)
        if os.access(unreadable, os.R_OK):
            self.skipTest("current user can read mode 000")
        result = self.run_cli(self.source, self.target, 2)
        self.assertEqual(result.returncode, 1)
        self.assertIn("c.txt", result.stderr)
        self.assertEqual(list(self.target.iterdir()), [])
        self.assertEqual(len(list(self.source.iterdir())), 3)

    def test_existing_output_is_preserved(self):
        for folder in (self.source, self.target):
            for name in ("a.txt", "b.txt"):
                (folder / name).write_text("same" if folder == self.source else "existing")
        result = self.run_cli(self.source, self.target, 1)
        self.assertEqual(result.returncode, 1)
        self.assertIn("already exists", result.stderr)
        self.assertEqual(len(list(self.source.iterdir())), 2)
        self.assertEqual((self.target / "b.txt").read_text(), "existing")

    def test_valid_run_moves_only_the_duplicate(self):
        for name in ("a.txt", "b.txt"):
            (self.source / name).write_text("same")
        (self.source / "unique.txt").write_text("unique")
        result = self.run_cli(self.source, self.target, "invalid")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.source / "unique.txt").read_text(), "unique")
        self.assertEqual(len(list(self.target.iterdir())), 1)
        self.assertEqual(len(list(self.source.iterdir())), 2)
