#!/usr/bin/env python3
"""Stage-Ausgaben bleiben bei Pfadaustausch von Installationen getrennt."""

import importlib.util
import os
import signal
import tempfile
import unittest
from pathlib import Path
from unittest import mock


REPO = Path(__file__).resolve().parent.parent


class StagingTests(unittest.TestCase):
    def setUp(self):
        language = mock.patch.dict(os.environ, NCPIN_LANGUAGE="de")
        language.start()
        self.addCleanup(language.stop)
        spec = importlib.util.spec_from_file_location("stage_helper", REPO / "tools/atomic_replace.py")
        self.helper = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.helper)
        self.temp = tempfile.TemporaryDirectory(prefix="ncpin-stage-")
        self.root = Path(self.temp.name).resolve()
        self.stage = self.root / "stage"
        self.protected = self.root / "protected"
        self.installed = self.root / "installed"
        self.protected.mkdir()
        self.installed.mkdir()
        self.sources = []
        for name in ("Lokal halten.app", "Speicher freigeben.app"):
            self.add_source(name)
            target = self.installed / name
            target.mkdir()
            (target / "data").write_text("old")

    def add_source(self, name):
        source = self.root / "sources" / name
        source.mkdir(parents=True)
        (source / "data").write_text("new")
        self.sources.append(str(source))

    def tearDown(self):
        self.temp.cleanup()

    def run_stage(self):
        self.helper.stage_artifacts(str(self.stage), str(self.protected),
                                    [str(path) for path in self.installed.iterdir()], self.sources)

    def assert_installation_unchanged(self):
        for name in ("Lokal halten.app", "Speicher freigeben.app"):
            self.assertEqual((self.installed / name / "data").read_text(), "old")

    def test_stage_is_idempotent_and_preserves_unrelated_files(self):
        self.stage.mkdir()
        (self.stage / "keep").write_text("unrelated")
        for _ in range(2):
            self.run_stage()
            self.assertEqual((self.stage / "keep").read_text(), "unrelated")
            for source in self.sources:
                self.assertEqual((self.stage / Path(source).name / "data").read_text(), "new")
            self.assertFalse(any(path.name.startswith(".ncpin-build-") for path in self.stage.iterdir()))
        self.assert_installation_unchanged()

    def test_failed_copy_cleans_partial_tree_and_retry_succeeds(self):
        def fail_copy(args, **kwargs):
            partial = Path(args[-1]).resolve()
            (partial / "partial").write_text("incomplete")
            raise self.helper.subprocess.CalledProcessError(1, args, stderr="injected ditto failure")

        with mock.patch.object(self.helper.subprocess, "run", side_effect=fail_copy):
            with self.assertRaises(self.helper.subprocess.CalledProcessError):
                self.run_stage()
        self.assertEqual(list(self.stage.iterdir()), [])
        self.run_stage()
        self.assertFalse(list(self.stage.glob(".ncpin-build-*")))
        self.assert_installation_unchanged()

    def test_copy_failure_preserves_an_unregistered_entry(self):
        def fail_copy(args, **kwargs):
            partial = Path(args[-1]).resolve()
            (partial / "partial").write_text("incomplete")
            (partial.parent / "unregistered").write_text("preserve")
            raise self.helper.subprocess.CalledProcessError(1, args)

        with mock.patch.object(self.helper.subprocess, "run", side_effect=fail_copy):
            with self.assertRaisesRegex(RuntimeError, "Zwischenstand prüfen unter"):
                self.run_stage()
        holding, = self.stage.iterdir()
        self.assertEqual(list(holding.iterdir()), [holding / "unregistered"])
        self.assertEqual((holding / "unregistered").read_text(), "preserve")
        self.assert_installation_unchanged()

    def test_cleanup_keeps_an_unpublished_artifact_with_changed_identity(self):
        entry_identity = self.helper._entry_identity
        run = self.helper.subprocess.run
        first_copy = None

        def copy(args, **kwargs):
            nonlocal first_copy
            if first_copy is not None:
                raise self.helper.subprocess.CalledProcessError(1, args)
            result = run(args, **kwargs)
            first_copy = str(Path(args[-1]).resolve().relative_to(self.stage))
            return result

        def observed_identity(path):
            identity = entry_identity(path)
            if path == first_copy and identity is not None:
                return identity[0], -1
            return identity

        with mock.patch.object(self.helper.subprocess, "run", side_effect=copy), \
                mock.patch.object(self.helper, "_entry_identity", side_effect=observed_identity):
            with self.assertRaisesRegex(RuntimeError, "Zwischenstand wurde ersetzt"):
                self.run_stage()
        holding, = self.stage.iterdir()
        preserved, = holding.iterdir()
        self.assertEqual(preserved.name, Path(self.sources[0]).name)
        self.assertEqual((preserved / "data").read_text(), "new")
        self.assert_installation_unchanged()

    def prepare_four_artifacts(self):
        self.add_source("three.workflow")
        self.add_source("four.workflow")
        self.stage.mkdir()
        old_names = [Path(source).name for index, source in enumerate(self.sources) if index != 1]
        for name in old_names:
            old = self.stage / name
            old.mkdir()
            (old / "data").write_text("old")
        return {name: "old" for name in old_names}

    def staged_contents(self):
        return {item.name: (item / "data").read_text() for item in self.stage.iterdir()}

    def test_later_copy_failure_preserves_the_whole_old_set(self):
        old = self.prepare_four_artifacts()
        run = self.helper.subprocess.run

        def copy(command, **kwargs):
            if Path(command[1]).name == "three.workflow":
                raise self.helper.subprocess.CalledProcessError(1, command)
            return run(command, **kwargs)

        with mock.patch.object(self.helper.subprocess, "run", side_effect=copy):
            with self.assertRaises(self.helper.subprocess.CalledProcessError):
                self.run_stage()
        self.assertEqual(self.staged_contents(), old)

    def test_interrupt_after_later_exchange_rolls_back_old_and_new_targets(self):
        old = self.prepare_four_artifacts()
        rename = self.helper._renamex
        interrupted = False

        def replace(source, target, flags):
            nonlocal interrupted
            rename(source, target, flags)
            if not source.startswith(".bundle-") and target == "three.workflow" and not interrupted:
                interrupted = True
                raise KeyboardInterrupt

        with mock.patch.object(self.helper, "_renamex", side_effect=replace):
            with self.assertRaises(KeyboardInterrupt):
                self.run_stage()
        self.assertTrue(interrupted)
        self.assertEqual(self.staged_contents(), old)

    def test_success_publishes_all_four_artifacts_and_cleans_up(self):
        self.prepare_four_artifacts()
        self.run_stage()
        self.assertEqual(self.staged_contents(), {Path(source).name: "new" for source in self.sources})

    def test_failure_after_extract_cleans_unpublished_artifact(self):
        rename = self.helper._renamex

        def fail_publish(source, destination, flags):
            if not source.startswith(".bundle-") and Path(destination).parent == Path("."):
                raise OSError("publish failed")
            return rename(source, destination, flags)

        with mock.patch.object(self.helper, "_renamex", side_effect=fail_publish):
            with self.assertRaisesRegex(OSError, "publish failed"):
                self.run_stage()
        self.assertEqual(list(self.stage.iterdir()), [])
        self.run_stage()
        self.assert_installation_unchanged()

    def test_failure_after_swap_restores_old_artifacts(self):
        self.run_stage()
        for source in self.sources:
            (self.stage / Path(source).name / "data").write_text("previous")
        original = self.helper._renamex
        interrupted = False

        def swap_then_fail(source, destination, flags):
            nonlocal interrupted
            original(source, destination, flags)
            if not source.startswith(".bundle-") and not interrupted and destination == "Speicher freigeben.app":
                interrupted = True
                raise OSError("after swap")

        with mock.patch.object(self.helper, "_renamex", side_effect=swap_then_fail):
            with self.assertRaisesRegex(OSError, "after swap"):
                self.run_stage()
        self.assertTrue(interrupted)
        self.assertFalse(list(self.stage.glob(".ncpin-build-*")))
        for source in self.sources:
            self.assertEqual((self.stage / Path(source).name / "data").read_text(), "previous")
        self.assert_installation_unchanged()

    def test_collision_before_bundle_publication_preserves_foreign_file(self):
        rename = self.helper._renamex

        def insert_file(source, destination, flags):
            if Path(source).name.startswith(".bundle-") and Path(destination).name.endswith(".app"):
                Path(destination).write_text("foreign")
            return rename(source, destination, flags)

        with mock.patch.object(self.helper, "_renamex", side_effect=insert_file):
            with self.assertRaises(RuntimeError):
                self.run_stage()
        holding, = self.stage.iterdir()
        self.assertEqual((holding / Path(self.sources[0]).name).read_text(), "foreign")

    def test_release_cleanup_is_bound_to_original_artifacts(self):
        receipt = self.helper.stage_artifacts(str(self.stage), str(self.protected), [], self.sources)
        saved = self.root / "saved"
        self.stage.rename(saved)
        self.stage.mkdir()
        (self.stage / "foreign").write_text("keep")
        self.assertFalse(self.helper.clean_release_stage(str(self.stage), receipt))
        self.assertEqual((self.stage / "foreign").read_text(), "keep")
        (saved / "unrelated").write_text("keep")
        self.assertFalse(self.helper.clean_release_stage(str(saved), receipt))
        self.assertEqual(list(saved.iterdir()), [saved / "unrelated"])

    def test_replacement_before_ditto_keeps_same_named_foreign_file(self):
        run = self.helper.subprocess.run
        saved = self.root / "original"
        name = Path(self.sources[0]).name

        def replace_before_copy(args, **kwargs):
            if saved.exists():
                return run(args, **kwargs)
            holding, = self.stage.iterdir()
            bundle = holding / name
            bundle.rename(saved)
            bundle.mkdir()
            (bundle / "data").write_text("foreign")
            return run(args, **kwargs)

        with mock.patch.object(self.helper.subprocess, "run", side_effect=replace_before_copy):
            with self.assertRaisesRegex(RuntimeError, "Zwischenstand prüfen unter"):
                self.run_stage()
        holding, = self.stage.iterdir()
        self.assertEqual((holding / name / "data").read_text(), "foreign")
        self.assertEqual((saved / "data").read_text(), "new")
        self.assert_installation_unchanged()

    def test_signal_after_mkdir_rolls_back_before_copy(self):
        mkdir = os.mkdir
        self.stage.mkdir()

        def interrupt(signum, _frame):
            raise SystemExit(128 + signum)

        for signum in (signal.SIGINT, signal.SIGHUP, signal.SIGTERM):
            previous = signal.signal(signum, interrupt)
            try:
                for at_holding in (True, False):
                    def mkdir_then_interrupt(path, *args, **kwargs):
                        mkdir(path, *args, **kwargs)
                        target = Path(path).name
                        if (target.startswith(".ncpin-build-") if at_holding
                                else target.startswith(".bundle-")):
                            signal.raise_signal(signum)

                    with self.subTest(signal=signum, holding=at_holding), \
                            mock.patch.object(os, "mkdir", side_effect=mkdir_then_interrupt), \
                            mock.patch.object(self.helper.subprocess, "run") as copy:
                        with self.assertRaises(SystemExit) as caught:
                            self.run_stage()
                        self.assertEqual(caught.exception.code, 128 + signum)
                        copy.assert_not_called()
                        self.assertEqual(list(self.stage.iterdir()), [])
            finally:
                signal.signal(signum, previous)

    def test_interrupted_copy_cleans_partial_tree(self):
        def interrupt(args, **kwargs):
            (Path(args[-1]) / "partial").write_text("incomplete")
            raise SystemExit(143)

        with mock.patch.object(self.helper.subprocess, "run", side_effect=interrupt):
            with self.assertRaises(SystemExit):
                self.run_stage()
        self.assertEqual(list(self.stage.iterdir()), [])

    def test_replaced_pending_artifact_is_preserved(self):
        rename = self.helper._renamex

        def replace_pending(source, destination, flags):
            if source.startswith(".bundle-") or Path(destination).parent != Path("."):
                return rename(source, destination, flags)
            held = Path(source)
            held.rename(self.root / "saved-new")
            held.mkdir()
            (held / "data").write_text("foreign")
            raise OSError("publish failed")

        with mock.patch.object(self.helper, "_renamex", side_effect=replace_pending):
            with self.assertRaisesRegex(RuntimeError, "Zwischenstand prüfen unter"):
                self.run_stage()
        preserved = list(self.stage.glob(".ncpin-build-*/Lokal halten.app"))
        self.assertEqual(len(preserved), 1)
        self.assertEqual((preserved[0] / "data").read_text(), "foreign")
        self.assert_installation_unchanged()

    def test_swap_after_identity_check_preserves_foreign_tree(self):
        self.run_stage()
        rename = self.helper._renamex
        replaced = False

        def replace_before_claim(source, destination, flags):
            nonlocal replaced
            if (not replaced and Path(source).parent.name.startswith(".ncpin-build-")
                    and Path(destination).parent.name.startswith(".ncpin-cleanup-")):
                replaced = True
                Path(source).rename(self.root / "saved-original")
                Path(source).mkdir()
                (Path(source) / "foreign").write_text("preserve")
            return rename(source, destination, flags)

        with mock.patch.object(self.helper, "_renamex", side_effect=replace_before_claim):
            with self.assertRaisesRegex(RuntimeError, "ersetzt; erhalten unter"):
                self.run_stage()
        self.assertTrue(replaced)
        foreign = list(self.stage.glob(".ncpin-cleanup-*/artifact/foreign"))
        self.assertEqual(len(foreign), 1)
        self.assertEqual(foreign[0].read_text(), "preserve")
        self.assertTrue((self.root / "saved-original" / "data").is_file())
        self.assert_installation_unchanged()

    def test_stage_swap_after_first_copy_cannot_overwrite_installation(self):
        original = self.helper.subprocess.run

        def copy_then_redirect(*args, **kwargs):
            result = original(*args, **kwargs)
            self.stage.rename(self.root / "moved-stage")
            self.stage.symlink_to(self.installed, target_is_directory=True)
            return result

        with mock.patch.object(self.helper.subprocess, "run", side_effect=copy_then_redirect):
            with self.assertRaisesRegex(RuntimeError, "verschoben"):
                self.run_stage()
        self.assert_installation_unchanged()

    def test_stage_swap_between_artifacts_cannot_overwrite_installation(self):
        original = self.helper._renamex

        def publish_then_redirect(source, destination, flags):
            original(source, destination, flags)
            if destination == "Lokal halten.app":
                self.stage.rename(self.root / "moved-stage")
                self.stage.symlink_to(self.installed, target_is_directory=True)

        with mock.patch.object(self.helper, "_renamex", side_effect=publish_then_redirect):
            with self.assertRaisesRegex(RuntimeError, "verschoben.*moved-stage"):
                self.run_stage()
        self.assert_installation_unchanged()

    def test_stage_replacement_at_same_path_is_rejected(self):
        original = self.helper.subprocess.run

        def copy_then_replace(*args, **kwargs):
            result = original(*args, **kwargs)
            self.stage.rename(self.protected / "moved-stage")
            self.stage.mkdir()
            (self.stage / "sentinel").write_text("replacement")
            return result

        with mock.patch.object(self.helper.subprocess, "run", side_effect=copy_then_replace):
            with self.assertRaisesRegex(RuntimeError, "verschoben"):
                self.run_stage()
        self.assertEqual((self.stage / "sentinel").read_text(), "replacement")
        self.assert_installation_unchanged()

    def test_intermediate_symlink_inserted_before_open_is_rejected(self):
        self.stage = self.root / "parent" / "stage"
        parent = self.stage.parent
        parent.mkdir()
        original = self.helper._open_directory

        def redirect_before_open(path, create=False, **kwargs):
            if create:
                parent.rename(self.root / "moved-parent")
                parent.symlink_to(self.installed, target_is_directory=True)
            return original(path, create=create, **kwargs)

        with mock.patch.object(self.helper, "_open_directory", side_effect=redirect_before_open):
            with self.assertRaises(OSError):
                self.run_stage()
        self.assertFalse((self.installed / "stage").exists())
        self.assert_installation_unchanged()


if __name__ == "__main__":
    unittest.main()
