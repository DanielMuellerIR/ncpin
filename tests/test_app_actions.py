#!/usr/bin/env python3
"""Der kompilierte App-Handler übergibt Aufträge ohne Download-Wartephase."""

import json
import subprocess
import tempfile
import unittest
from pathlib import Path


REPO = Path(__file__).resolve().parent.parent


class AppActionTests(unittest.TestCase):
    def test_compiled_handlers_submit_without_wait_and_preserve_paths(self):
        template = (REPO / 'apps/ncpin-app.applescript.tmpl').read_text()
        with tempfile.TemporaryDirectory(prefix='ncpin-app-action-') as tmp:
            root = Path(tmp)
            recorded = root / 'arguments.json'
            cli = root / "CLI O'Brien.py"
            cli.write_text(
                'import json, sys\nfrom pathlib import Path\n'
                'Path(%r).write_text(json.dumps(sys.argv[1:]))\n' % str(recorded))
            paths = [str(root / "Datei O'Brien.txt"), str(root / 'Zweite Datei.txt')]
            for action in ('local', 'online'):
                with self.subTest(action=action):
                    source = template.replace('@@ACTION@@', action).replace('@@LABEL@@', action)
                    # Nur die Bundle-Auflösung wird ersetzt; der produktive
                    # Auftrags-Handler samt Shell-Quoting läuft unverändert.
                    start = source.index('on ncpinPath()')
                    end = source.index('end ncpinPath', start) + len('end ncpinPath')
                    source = (source[:start] + 'on ncpinPath()\nreturn ' +
                              json.dumps(str(cli)) + '\nend ncpinPath' + source[end:])
                    script = root / 'action.applescript'
                    script.write_text(source)
                    bundle = root / (action + '.app')
                    compiled = subprocess.run(
                        ['/usr/bin/osacompile', '-o', str(bundle), str(script)],
                        capture_output=True, text=True, timeout=15)
                    self.assertEqual(compiled.returncode, 0, compiled.stderr)
                    driver = root / 'driver.applescript'
                    driver.write_text(
                        'on run argv\nset appScript to load script POSIX file (item 1 of argv)\n'
                        'tell appScript to runNcpin({item 2 of argv, item 3 of argv})\nend run\n')
                    result = subprocess.run(
                        ['/usr/bin/osascript', str(driver),
                         str(bundle / 'Contents/Resources/Scripts/main.scpt')] + paths,
                        capture_output=True, text=True, timeout=10)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(json.loads(recorded.read_text()), [action] + paths)
                    recorded.unlink()

    def test_compiled_online_handler_reports_folder_failure(self):
        source = (REPO / 'apps/ncpin-app.applescript.tmpl').read_text()
        source = source.replace('@@ACTION@@', 'online').replace('@@LABEL@@', 'Speicher freigeben')
        with tempfile.TemporaryDirectory(prefix='ncpin-app-online-') as tmp:
            root = Path(tmp)
            folder = root / "Ordner O'Brien"
            folder.mkdir()
            cli = root / 'ncpin'
            cli.write_text(
                'import sys\n'
                'assert sys.argv[1:] == ["online", %r]\n' % str(folder) +
                'print("Hinweis: Speicherfreigabe wirkt rekursiv", file=sys.stderr)\n'
                'print("✗ " + sys.argv[-1] + " — Datei noch nicht synchronisiert")\n'
                'sys.exit(1)\n')
            for name, body in (
                ('ncpinPath()', 'return ' + json.dumps(str(cli))),
                ('confirmRecursiveRelease(posixPaths)', 'return true'),
                ('showPinError(errMsg)', 'error errMsg'),
            ):
                handler = name.split('(')[0]
                start = source.index('on ' + name)
                end = source.index('end ' + handler, start)
                source = source[:start] + 'on ' + name + '\n' + body + '\n' + source[end:]
            compiled = root / 'online.scpt'
            subprocess.run(
                ['/usr/bin/osacompile', '-o', str(compiled)], input=source, text=True,
                check=True, capture_output=True, timeout=15)
            driver = root / 'driver.applescript'
            driver.write_text(
                'on run argv\nset appScript to load script POSIX file (item 1 of argv)\n'
                'tell appScript to runNcpin({item 2 of argv})\nend run\n')
            result = subprocess.run(
                ['/usr/bin/osascript', str(driver), str(compiled), str(folder)],
                capture_output=True, text=True, timeout=12)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(str(folder) + ' — Datei noch nicht synchronisiert', result.stderr)

    def test_compiled_local_handler_retries_only_after_confirmation(self):
        source = (REPO / 'apps/ncpin-app.applescript.tmpl').read_text()
        source = source.replace('@@ACTION@@', 'local').replace('@@LABEL@@', 'Lokal halten')
        with tempfile.TemporaryDirectory(prefix='ncpin-app-recovery-') as tmp:
            root = Path(tmp)
            calls = root / 'calls.jsonl'
            cli = root / 'ncpin'
            cli.write_text(
                'import json, sys\n'
                'args = sys.argv[1:]\n'
                'with open(%r, "a") as log:\n' % str(calls) +
                '    log.write(json.dumps(args) + "\\n")\n'
                'if "--json" in args:\n'
                '    print(json.dumps([{"error_code": "stale_placeholder_inode",'
                ' "path": args[-1] + ".nextcloud", "error": "Inode mismatch"}]))\n'
                '    sys.exit(1)\n')
            for name, body in (
                ('ncpinPath()', 'return ' + json.dumps(str(cli))),
                ('confirmNextcloudDownload(filePath)',
                 'return filePath ends with "Öffnen.mp4.nextcloud"'),
                ('showPinError(errMsg)', 'error errMsg'),
            ):
                handler = name.split('(')[0]
                start = source.index('on ' + name)
                end = source.index('end ' + handler, start)
                source = source[:start] + 'on ' + name + '\n' + body + '\n' + source[end:]
            compiled = root / 'local.scpt'
            subprocess.run(
                ['/usr/bin/osacompile', '-o', str(compiled)], input=source, text=True,
                check=True, capture_output=True, timeout=15)
            driver = root / 'driver.applescript'
            driver.write_text(
                'on run argv\nset appScript to load script POSIX file (item 1 of argv)\n'
                'tell appScript to runNcpin({item 2 of argv})\n'
                'tell appScript to runNcpin({item 3 of argv})\nend run\n')
            accepted = str(root / "O'Brien Öffnen.mp4")
            cancelled = str(root / 'Abbrechen.mp4')
            result = subprocess.run(
                ['/usr/bin/osascript', str(driver), str(compiled), accepted, cancelled],
                capture_output=True, text=True, timeout=12)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual([json.loads(line) for line in calls.read_text().splitlines()], [
                ['local', '--json', accepted],
                ['local', '--open-with-nextcloud', accepted],
                ['local', '--json', cancelled],
            ])


if __name__ == '__main__':
    unittest.main()
