**🌐 Sprache / Language:** [English](README.md) · [Deutsch](README.de.md)

# ncpin

ncpin keeps Nextcloud files and folders available locally on macOS or makes
them online-only. Nextcloud then downloads the files or replaces local
copies with small placeholders.

Use the command line or drop files onto one of the two apps. Both work
without the Nextcloud Finder extension's menu.

ncpin requires a Nextcloud sync folder with virtual files in `suffix` mode.
It uses a local Unix socket with clients up to v33. From v34 onward,
Nextcloud reads pin requests from renames of `.nextcloud` files. ncpin
chooses the available route automatically. In a source checkout, run
`./ncpin doctor` to see which route it found. [How it works](#how-it-works)

## Installation

To install the two apps from the notarized DMG, drag them into Applications.
Run `./ncpin` to use the CLI directly from the source checkout. The installer
also sets up the command-line symlink and Finder Quick Actions.

```sh
./install.sh   # from the source checkout
```

The installer is idempotent and per Mac:

1. links the `ncpin` CLI from the checkout into a standard bin directory,
2. builds two apps into `/Applications` (**Keep Local** and **Free Up Space**) — that target requires a notarized build, see below,
3. installs two Finder **Quick Actions** (right-click → Quick Actions).

Keep the checkout in place while using the CLI link. The installer reports
if the directory for the link is outside `PATH`.

Apps and workflows are fully built and verified in a temporary directory before they are installed
with an atomic replacement. Existing unrelated apps, workflows, or CLI targets with the same name
are never overwritten by default. Use `./install.sh --force` for an intentional takeover.
Since ncpin 1.3.6, all five previous artifacts are retained until installation and app registration
finish. A later failure restores them in reverse order; a failed first installation removes the
new artifacts. If another process replaces a target during rollback, the installer preserves the
backup and reports its path instead of overwriting the changed target.
`./install.sh --uninstall` removes only artifacts with the matching ncpin ownership marker or the
exact ncpin symlink.

Since 1.4.0, the installer provides bilingual apps and Quick Actions. ncpin
uses German if German is first in the macOS language preferences and English
otherwise. The names on disk remain `Lokal halten` and `Speicher freigeben`.
Finder can choose a name from another preferred language if the bundle has
resources for it. Run the installer again to update existing apps and workflows.

Commands, flags, JSON keys, state values and error codes are the same in both
languages. The JSON `error` field contains a translated message. For scripts,
use exit codes and `error_code` where available. [Changelog](CHANGELOG.md)

### Signing, notarization and permissions

If a **Developer ID** certificate is present in your keychain, `install.sh` automatically signs the
two apps (Developer ID + hardened runtime), **notarizes and staples** them, and then checks them with
Gatekeeper. Any signing, notary, staple, or Gatekeeper failure aborts installation and preserves the
previously installed version. Without a certificate it falls back to local ad-hoc signing — such a
build works locally (on first launch you may need to right-click → Open once), but it is **never**
installed into `/Applications`: that folder holds bundles with a stapled notarization ticket only.
The installer stops with exit code 2 before it builds anything, and the same applies to
`NCPIN_NOTARIZE=0`. A plain build (`./build.sh <dir>` or `./install.sh --stage-only <dir>`) also
refuses `/Applications` with exit code 2 because staging does not validate a notarization ticket.
Staging also rejects overlap with configured installation targets, including aliases.
Choose one of these instead:

```sh
./build.sh                            # apps stay in the project folder build/
NCPIN_APPS_DIR="$HOME/Applications" ./install.sh  # use a per-user destination for the apps
```

The build and release scripts leave installed apps alone.

```sh
./build.sh ./build-test           # build in a directory of your choice
./release.sh                      # signed and notarized build/dmg/ncpin.dmg
./release.sh --no-finder-layout   # skip the Finder window layout (headless)
```

> The DMG contains the two apps and a bilingual `README.txt`. Run `./install.sh`
> to create the CLI symlink and the Finder Quick Actions under `~/Library/Services`.

Each app carries its own copy of the `ncpin` CLI inside the bundle
(`Contents/Resources/ncpin`) and resolves it through a bundle-relative path at runtime. No absolute
path of the build machine ends up in a droplet, so the apps keep working after being dragged out of
the DMG onto another Mac or moved somewhere else. To update the CLI inside the apps, run `./install.sh` again or replace both
apps with a newly built DMG. Finder Quick Actions use the CLI inside the app
at the original installation path.

The apps validate and submit the request, then confirm the handoff. Nextcloud completes downloads or storage release in the background. To wait for the final state explicitly, use the CLI with `--wait`.

When a single `.nextcloud` file has a stale sync-journal entry, **Keep Local** offers **Download with Nextcloud**. After you confirm, the client downloads the file and may open it in your default app. To change the availability of an entire folder, use the folder’s Availability menu in Nextcloud settings.

- The installer looks up the Developer ID automatically or uses
  `NCPIN_SIGN_ID`. An empty value selects ad hoc signing. `NCPIN_NOTARIZE=0`
  disables notarization. The installer looks up the profile name in
  `NCPIN_NOTARY_PROFILE`, then `NOTARY_PROFILE`, then the local Git setting
  `ncpin.notaryProfile`. For releases, use `NOTARY_PROFILE` or the Git setting.
- When you click the app in the Finder toolbar, it reads the current Finder
  selection through Apple Events. On first use macOS asks
  *"… wants to control Finder"* → **Allow** (System Settings → Privacy & Security → Automation).
  The apps carry the `com.apple.security.automation.apple-events` entitlement so the hardened
  runtime permits this; without it macOS blocks the event before even prompting (error `-1743`).

## Command-line use

```sh
ncpin local  ~/Nextcloud/Movie.mp4      # fetch locally (hydrate)
ncpin online ~/Nextcloud/Movie.mp4      # free up space (dehydrate)
ncpin toggle ~/Nextcloud/Folder         # toggle (a folder is recursive)
ncpin status ~/Nextcloud/Movie.mp4      # show current state
ncpin doctor                            # check client / transport / sync folders

ncpin local --wait ~/Nextcloud/Movie.mp4 # block until the state is reached
ncpin local --open-with-nextcloud ~/Nextcloud/Movie.mp4 # allow Nextcloud to download and open
ncpin status --json ~/Nextcloud/*.pdf    # JSON array with one result per path
```

`local`, `online`, and `toggle` require one or more paths and accept `--wait`/`--timeout`; `status`
requires one or more paths, `list` exactly one, and `doctor` none. Invalid arity or options return
exit 2 before any transport is touched. Options may appear between multiple paths, including when
running with the macOS system Python.

Folder actions apply recursively. With the rename transport, ncpin skips
symbolic links and hidden entries. Before freeing folder contents, the CLI prints a recursive-action notice (unless `--json` or `--quiet` is used); apps and Quick Actions ask for confirmation before changing the first selected item. `list` omits names containing line breaks so they cannot become separate picker entries. An unreadable folder returns exit 1.

The file suffix is resolved automatically: it doesn't matter whether you pass `Movie.mp4` or the
placeholder `Movie.mp4.nextcloud`.

### Exit codes

| Code | Meaning |
|------|---------|
| 0 | ok |
| 1 | runtime error (client not running / no transport / not synced yet / `--wait` timeout) |
| 2 | usage error (bad arguments) |
| 3 | one or more paths not found, or not inside a Nextcloud folder |

### JSON example

```sh
$ ncpin status --json ~/Nextcloud/Examples/Nextcloud\ intro.mp4
[
  {
    "path": "/Users/.../Nextcloud/Examples/Nextcloud intro.mp4.nextcloud",
    "op": "status",
    "state": "online"
  }
]
```

`state` is `local`, `online`, or `unknown`.

### Configuration via environment variables

- `NCPIN_SUFFIX` — placeholder suffix (default `.nextcloud`; ownCloud: `.owncloud`)
- `NCPIN_SOCKET` — strictly force a socket path. A stale override is an error and never falls back
  to a different socket **or to the rename transport**. Automatic discovery accepts only Unix
  sockets that answer with at least one `REGISTER_PATH`.
- `NCPIN_CONFIG` — strictly force the client-config path (`nextcloud.cfg`) the rename transport
  reads its sync roots from (mainly for tests).

## Use in Finder

Dropping files onto the apps works without the Finder extension or
permission to control Finder.

- Put the two apps from `/Applications` in the **Dock**. Select file(s) in Finder and **drag** them
  onto the Dock icon → hydrate / free up space. Needs neither Finder extensions nor AppleEvents.
- Alternatively, drag files directly onto the app (in the Dock, in Finder, or with the app set as a
  drop target in the Finder toolbar).

**Keep Local** asks before handing a file with outdated placeholder information to Nextcloud.
**Free Up Space** asks before making all files in a folder and its subfolders online-only.

<p>
  <img src="docs/screenshots/keep-local-en.png" width="420" alt="Keep Local offers to download a file with Nextcloud and warns that it may open afterwards.">
  <img src="docs/screenshots/free-up-space-en.png" width="420" alt="Free Up Space asks for confirmation before processing all files and subfolders. Cancel is selected by default.">
</p>

### Quick Actions and toolbar

- **Right-click → Quick Actions → “Keep Local (Nextcloud)” / “Free Up Space (Nextcloud)”**.
- **Toolbar click:** ⌘-drag the app into the Finder toolbar, then click it inside a Nextcloud folder.
  If something is selected, it acts on the selection; otherwise a **picker** lists the current
  folder's contents (multi-select, OK/Cancel, Esc cancels) — no drag, so no risk of accidentally
  moving a folder by missing the icon. (Requires working Finder AppleEvents.)

> **Known limitation (macOS 26.x on some Macs):** the Finder extension/services system can be
> broken — then the Quick Actions don't appear, and Finder AppleEvents time out (`-1712`), so the
> toolbar **click** doesn't work (the app then aborts after 5 s with a specific notice instead of
> hanging). A denied Automation permission (`-1743`) is reported separately, and only a genuinely
> empty selection opens the folder picker. Both error paths point to the **droplet** and **CLI**
> fallbacks; selected paths are not written to a persistent debug log. Symptoms of the same defect:
> the FinderSync extension can't be enabled, and third-party Quick Actions (e.g. PeaZip) disappear
> intermittently.
> A **restart** can revive the subsystem; a plain `killall Finder` often isn't enough.

If the Quick Actions don't show up (on a healthy Finder): System Settings → Login Items &
Extensions → Extensions → Finder → check the boxes, then `killall Finder`.

## How it works

### Socket transport (client up to v33)

The client listens on a Unix socket in its App Group container:

```
~/Library/Group Containers/<TeamID>.com.nextcloud.desktopclient/s
```

Protocol (line-based, UTF-8, each line terminated with `\n`):

```
REGISTER_PATH:/Users/.../Nextcloud         # sent by the server on connect
GET_MENU_ITEMS:<path>                       # returns, among other things, the current pin state
MAKE_AVAILABLE_LOCALLY:<path>               # hydrate / pin "always local"
MAKE_ONLINE_ONLY:<path>                     # dehydrate / free up space
```

ncpin reads the current state in a localization-independent way: from which menu action is
currently active (not greyed out), not from the label text.

### Rename transport (client v34+)

Client v34 removed the socket API on macOS; its XPC replacement only accepts Nextcloud's own
signed processes. ncpin therefore drives the sync engine through the mechanism it has built in
for suffix mode ([discovery.cpp](https://github.com/nextcloud/desktop/blob/stable-34.0/src/libsync/discovery.cpp)):

- **hydrate:** rename `file.pdf.nextcloud` → `file.pdf`. Before the rename, ncpin requires a
  virtual journal record whose inode and mtime match the 1-byte placeholder. A stale inode would
  make the client create a conflict copy instead of recognizing the download request, so ncpin
  rejects the rename. For a single file, `local --open-with-nextcloud` allows handoff to
  Nextcloud's document handler in this case. It may open the file after downloading it;
- **dehydrate:** rename `file.pdf` → `file.pdf.nextcloud` — the client replaces the content with
  a 1-byte placeholder. The engine only accepts this if size and mtime still match its sync
  journal. The running client locks the journal, so ncpin checks a temporary
  copy, using an APFS clone when possible. If the values differ, ncpin rejects
  the request before renaming the file. A repeated request recognizes a full-content file with
  the suffix as already submitted if its inode, size and modification time match the regular
  file in the journal. `--wait` still waits for the 1-byte placeholder;
- **state:** read directly from the filesystem — a placeholder is `<name>.nextcloud` with exactly
  1 byte (the same heuristic the engine itself uses);
- **sync roots:** taken from the client's `nextcloud.cfg` (folders with `virtualFilesMode=suffix`);
  the same path-boundary checks apply as with the socket transport;
- **folders:** recursed by ncpin itself. Both hydration and dehydration preflight the complete
  tree before the first rename, so one stale journal entry or one not-yet-synced file cannot leave
  an intentionally half-converted folder.

ncpin reports a genuine 1-byte file with the placeholder suffix as `online`
because its size and name match a placeholder.

## Tests / latency benchmark

`tests/latency_bench.py` measures the per-call **overhead** (connect + handshake + one state
query, no network) and acts as a regression gate, so future changes can't silently make the
drop→done latency creep back up. It runs against the same interpreter the droplet apps use
(macOS system python `/usr/bin/python3`), not your login-shell python.

```bash
python3 tests/latency_bench.py            # measure overhead, check the gate (exit 0/1/2)
python3 tests/latency_bench.py --json      # machine-readable (for CI / agents)
python3 tests/latency_bench.py --roundtrip --sample /path/to/disposable-fixture
```

`--roundtrip` mutates state and therefore always requires an explicitly selected, disposable file
fixture inside a registered sync root. The benchmark reads the initial state, validates every
individual run, and restores the verified state in `finally` even after an error. It never performs
a blind counter-operation when the state cannot be determined safely.

Run the deterministic fake-socket, rename-transport, parser, benchmark, and isolated installer
suite with:

```bash
PYTHONDONTWRITEBYTECODE=1 /usr/bin/python3 -m unittest discover -s tests -p 'test_*.py' -v
```

Exit codes: `0` gate green · `1` overhead over threshold (default 1.0 s) or wrong state ·
`2` precondition missing (no client/transport — `ncpin doctor` must be green first).

## Requirements

- macOS, a running Nextcloud desktop client with a sync folder in **virtual-files mode**
  (`suffix`). Clients up to v33 are driven over the socket API, v34+ over the rename transport.
- python3 ≥ 3.7 — no external dependencies. The system python that ships with macOS
  (`/usr/bin/python3`) is enough; the droplet apps invoke exactly that.
- Safety guard: ncpin only touches real, symlink-resolved paths **inside** a registered Nextcloud
  folder and rechecks that boundary immediately before filesystem and transport operations.

## Data handling

ncpin submits requests locally. The Nextcloud client handles downloads and
sync. For rename checks, ncpin makes a temporary copy of the sync journal
and removes it on normal completion. `ncpin doctor --json` can include local
folder and configuration paths.

## License

ncpin uses the [MIT license](LICENSE). Builds from this checkout include a
copy at `Contents/Resources/LICENSE` in both app bundles.
