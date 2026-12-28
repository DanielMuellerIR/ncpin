#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Prüft einen frühen Release-Abbruch ohne Schlüsselbund, Mount oder GUI."""

import os
import select
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


REPO = Path(__file__).resolve().parent.parent


class ReleaseTests(unittest.TestCase):
    def test_second_release_leaves_first_runs_intermediate_files_untouched(self):
        with tempfile.TemporaryDirectory(prefix="ncpin-release-lock-") as temp:
            root = Path(temp)
            shutil.copy2(REPO / "release.sh", root / "release.sh")
            (root / "tools").mkdir()
            shutil.copy2(REPO / "tools/language.zsh", root / "tools")
            installer = root / "install.sh"
            installer.write_text('#!/bin/zsh\nprint -r -- first-build-ready\nread -r reply\nexit 1\n')
            installer.chmod(0o755)
            fakebin = root / "bin"
            fakebin.mkdir()
            xcrun = fakebin / "xcrun"
            xcrun.write_text("#!/bin/zsh\nexit 0\n")
            xcrun.chmod(0o755)
            env = dict(os.environ, NCPIN_LANGUAGE="de", PATH=str(fakebin) + ":/usr/bin:/bin", NOTARY_PROFILE="fixture")
            command = ["/bin/zsh", str(root / "release.sh"), "--no-finder-layout"]
            with subprocess.Popen(command, cwd=root, env=env, stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE) as first:
                try:
                    # Bytes statt TextIOWrapper: select sieht Zeilen nur ohne Vorpuffer sicher.
                    pending = b""
                    while b"first-build-ready\n" not in pending:
                        self.assertTrue(select.select([first.stdout], [], [], 5)[0])
                        chunk = os.read(first.stdout.fileno(), 4096)
                        self.assertTrue(chunk, pending)
                        pending += chunk
                    dist = root / "build/dmg"
                    active = [dist / "ncpin-rw.dmg", dist / "ncpin-unfertig.dmg"]
                    for image in active:
                        image.write_bytes(b"first build")

                    second = subprocess.run(command, cwd=root, env=env, stdin=subprocess.DEVNULL,
                                            capture_output=True, text=True, timeout=5)
                    self.assertEqual(second.returncode, 2, second.stderr)
                    self.assertIn("Release-Sperre", second.stderr)
                    self.assertEqual([image.read_bytes() for image in active], [b"first build"] * 2)
                    first.communicate(input=b"stop\n", timeout=5)
                finally:
                    if first.poll() is None:
                        first.kill()
                        first.communicate()

    def run_finalization(self, root):
        source = (REPO / "release.sh").read_text()
        finalization = source[source.index("# Erst jetzt den kanonischen Namen vergeben:"):]
        script = ('set -euo pipefail\nPARTIAL_DMG="ncpin-unfertig.dmg"\nDMG="ncpin.dmg"\n'
                  + (REPO / "tools/language.zsh").read_text() + finalization)
        return subprocess.run(["/bin/zsh", "-c", script], cwd=root,
                              capture_output=True, text=True, timeout=10)

    def test_directory_collision_preserves_verified_image_and_reports_failure(self):
        with tempfile.TemporaryDirectory(prefix="ncpin-release-") as temp:
            root = Path(temp)
            image = root / "ncpin-unfertig.dmg"
            image.write_bytes(b"verified-image")
            destination = root / "ncpin.dmg"
            destination.mkdir()
            (destination / "sentinel").write_text("keep")
            result = self.run_finalization(root)
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn("RELEASE OK", result.stdout)
            self.assertEqual(image.read_bytes(), b"verified-image")
            self.assertEqual((destination / "sentinel").read_text(), "keep")
            self.assertEqual(list(destination.iterdir()), [destination / "sentinel"])

    def test_finalization_replaces_previous_image_at_exact_path(self):
        with tempfile.TemporaryDirectory(prefix="ncpin-release-") as temp:
            root = Path(temp)
            (root / "ncpin-unfertig.dmg").write_bytes(b"verified-image")
            destination = root / "ncpin.dmg"
            destination.write_bytes(b"old-image")
            result = self.run_finalization(root)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("RELEASE OK", result.stdout)
            self.assertEqual(destination.read_bytes(), b"verified-image")
            self.assertFalse((root / "ncpin-unfertig.dmg").exists())

    def test_stage_replacement_at_stapler_failure_is_preserved(self):
        with tempfile.TemporaryDirectory(prefix="ncpin-stapler-") as temp:
            root = Path(temp)
            (root / "tools").mkdir()
            for filename in ("release.sh", "tools/language.zsh", "tools/atomic_replace.py"):
                shutil.copy2(REPO / filename, root / filename)
            installer = root / "install.sh"
            installer.write_text("""#!/bin/zsh
set -eu
mkdir -p "$2/Lokal halten.app"
print -r -- "$2" > stage
python3 - "$2" >&3 <<'SCRIPT'
import os, json, sys
info = os.stat(sys.argv[1])
print(json.dumps({"stage":[info.st_dev, info.st_ino],"items":{}}))
SCRIPT
""")
            installer.chmod(0o755)
            tool = root / "xcrun"
            tool.write_text("""#!/bin/zsh
set -eu
[[ "$1" == notarytool ]] && exit 0
stage=$(cat stage)
mv "$stage" saved
mkdir "$stage"
echo keep > "$stage/other"
exit 1
""")
            tool.chmod(0o755)
            env = dict(os.environ, PATH=str(root) + ":/usr/bin:/bin", NOTARY_PROFILE="fixture",
                       NCPIN_LANGUAGE="en", NCPIN_SIGN_ID="fixture")
            result = subprocess.run(["/bin/zsh", "release.sh", "--no-finder-layout"],
                                    cwd=root, env=env, capture_output=True, text=True, timeout=15)
            self.assertEqual(result.returncode, 1, result.stderr)
            stage = root / (root / "stage").read_text().strip()
            self.assertEqual((stage / "other").read_text(), "keep\n")
            self.assertIn("preserved", result.stderr)

    def test_failed_build_and_retry_preserve_recovery_files_and_previous_image(self):
        with tempfile.TemporaryDirectory(prefix="ncpin-release-") as temp:
            root = Path(temp)
            shutil.copy2(REPO / "release.sh", root / "release.sh")
            (root / "tools").mkdir()
            shutil.copy2(REPO / "tools/language.zsh", root / "tools")
            installer = root / "install.sh"
            installer.write_text("""#!/bin/zsh
set -eu
mkdir -p "$2/.ncpin-build-fixture"
print -r -- "$2" >> stages
print -r -- "$ATTEMPT" > "$2/.ncpin-build-fixture/foreign"
exit 1
""")
            installer.chmod(0o755)
            fakebin = root / "bin"
            fakebin.mkdir()
            xcrun = fakebin / "xcrun"
            xcrun.write_text("#!/bin/zsh\nexit 0\n")
            xcrun.chmod(0o755)
            image = root / "build" / "dmg" / "ncpin.dmg"
            image.parent.mkdir(parents=True)
            image.write_bytes(b"previous-verified-image")
            env = dict(os.environ, NCPIN_LANGUAGE="de", PATH=str(fakebin) + ":/usr/bin:/bin",
                       NOTARY_PROFILE="fixture", NCPIN_SIGN_ID="fixture")
            for attempt in ("first", "retry"):
                result = subprocess.run(["/bin/zsh", str(root / "release.sh"), "--no-finder-layout"],
                                        cwd=root, env=dict(env, ATTEMPT=attempt),
                                        capture_output=True, text=True, timeout=15)
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            first, retry = (root / "stages").read_text().splitlines()
            self.assertEqual((root / first / ".ncpin-build-fixture/foreign").read_text(), "first\n")
            self.assertNotEqual(first, retry)
            self.assertTrue(image.exists(), result.stdout + result.stderr)
            self.assertEqual(image.read_bytes(), b"previous-verified-image")


if __name__ == "__main__":
    unittest.main()
