#!/usr/bin/env python3
"""Sprache der CLI, macOS-Präferenz und sprachunabhängige Schnittstellen."""

import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock

from test_ncpin import load_ncpin


REPO = Path(__file__).resolve().parents[1]


class LocalizationTests(unittest.TestCase):
    def test_only_first_preference_counts_even_without_shell_locale(self):
        cli = load_ncpin()
        cases = [
            (b'(\n    "de-CH",\n    "en-US"\n)', "de"),
            (b"(de)", "de"), (b"(de_AT, fr)", "de"),
            (b'("fr-FR", "de-DE", "en")', "en"),
            (b"(en, de)", "en"), (b"(den)", "en"), (b"()", "en"),
        ]
        with mock.patch.dict(os.environ, {}, clear=True):
            for preferences, expected in cases:
                with self.subTest(preferences=preferences), mock.patch.object(
                        subprocess, "check_output", return_value=preferences):
                    self.assertEqual(cli.primary_language(), expected)
            with mock.patch.object(subprocess, "check_output", side_effect=OSError):
                self.assertEqual(cli.primary_language(), "en")

    def test_clean_system_python_help_and_usage_errors(self):
        for language, heading, help_text, error in [
                ("de-AT", "Aufruf:", "Zielzustand", "positive endliche Zahl"),
                ("en-GB", "usage:", "requested state", "positive finite number"),
                ("fr-FR", "usage:", "requested state", "positive finite number")]:
            with self.subTest(language=language):
                def run(*args):
                    return subprocess.run(
                        ["/usr/bin/python3", "-B", str(REPO / "ncpin"), "local", *args],
                        env={"PATH": "/usr/bin:/bin", "NCPIN_LANGUAGE": language},
                        capture_output=True, text=True, timeout=8)

                help_result = run("--help")
                self.assertEqual(help_result.returncode, 0)
                self.assertIn(heading, help_result.stdout)
                self.assertIn(help_text, help_result.stdout)
                bad = run("--timeout", "nan", "test")
                self.assertEqual(bad.returncode, 2)
                self.assertIn(error, bad.stderr)

    def test_translated_status_and_errors_preserve_machine_values_and_paths(self):
        with tempfile.TemporaryDirectory() as root:
            file = Path(root).resolve() / "nicht gefunden.txt"
            file.touch()
            for language, status, message in [
                    ("de", "lokal", "nicht in einem Nextcloud-Ordner"),
                    ("en", "local", "outside a Nextcloud folder")]:
                cli = load_ncpin(language)
                with self.subTest(language=language), mock.patch.object(
                        cli, "discover_socket_with_paths", return_value=("fixture", [root])), \
                        mock.patch.object(cli, "query_state", return_value="local"):
                    output = io.StringIO()
                    with contextlib.redirect_stdout(output):
                        self.assertEqual(cli.main(["status", str(file)]), 0)
                    self.assertEqual(output.getvalue().split(maxsplit=1), [status, str(file) + "\n"])
                    output = io.StringIO()
                    with contextlib.redirect_stdout(output):
                        self.assertEqual(cli.main(["status", "--json", str(file), "/"]), 3)
                    rows = json.loads(output.getvalue())
                    self.assertEqual(rows[0], {"op": "status", "path": str(file), "state": "local"})
                    self.assertEqual(rows[1], {"op": "status", "path": "/", "error": message})

    def test_installer_and_release_help(self):
        for script in ("install.sh", "release.sh"):
            for language, heading in (("de-CH", "Aufruf:"), ("ja-JP", "Usage:")):
                with self.subTest(script=script, language=language):
                    result = subprocess.run(
                        ["/bin/zsh", str(REPO / script), "--help"],
                        env=dict(os.environ, NCPIN_LANGUAGE=language),
                        capture_output=True, text=True, timeout=5)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertTrue(result.stdout.startswith(heading), result.stdout)
