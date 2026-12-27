**🌐 Sprache / Language:** [English](README.md) · [Deutsch](README.de.md)

# ncpin

Set the Nextcloud virtual-files pin state from the command line — **bypassing the broken Finder menu.**

> **ℹ️ Client v34 changed everything under the hood — ncpin 1.2 adapts automatically.**
> Client v34.0.0 (released 2026-07-28) removed the local socket API on macOS
> ([PR #9463](https://github.com/nextcloud/desktop/pull/9463)): Finder integration now runs over
> XPC, and the client only accepts connections from processes signed with Nextcloud's own team ID —
> ncpin's original transport was gone, with no configuration switch to bring it back.
> Since **ncpin 1.2** the tool therefore uses a second transport on v34+: the sync engine itself
> accepts pin requests as **file renames** in suffix mode
> ([discovery.cpp](https://github.com/nextcloud/desktop/blob/stable-34.0/src/libsync/discovery.cpp):
> *"A suffix vfs file can be downloaded by renaming it to remove the suffix"* — and the reverse
> rename requests dehydration). Clients up to v33 keep using the classic socket; `ncpin doctor`
> shows which transport is active.

For files and folders inside your Nextcloud sync folder, ncpin sets the pin state:

- **keep local** (hydrate / "Always keep on this device") — downloads the real file
- **free up space** (dehydrate / "Online only") — replaces it with a tiny placeholder

## Why

The Nextcloud client normally offers these actions in the Finder right-click menu through its
**FinderSync extension**. On some macOS versions (observed: macOS 26.x with Nextcloud 33.0.5) that
extension can't be kept enabled — and then the menu is gone entirely.

ncpin works around it: the extension is just a messenger. Depending on the client version, ncpin
uses one of two transports (chosen automatically):

- **Socket transport (client up to v33):** the running client offers a local Unix socket; ncpin
  sends the exact same commands (`MAKE_AVAILABLE_LOCALLY` / `MAKE_ONLINE_ONLY`) the extension
  would send.
- **Rename transport (client v34+):** v34 removed that socket. But the sync engine still reads pin
  requests from the filesystem in suffix mode: renaming `file.pdf.nextcloud` → `file.pdf` makes the
  client download the file; the reverse rename makes it dehydrate. ncpin performs exactly these
  renames, reads the state straight from the filesystem, takes the sync roots from the client's
  `nextcloud.cfg`, and verifies every rename against the client's sync journal. Hydration requires
  a virtual record with matching inode and mtime; dehydration requires matching size and mtime.
  A mismatch is rejected before any file in a folder is renamed.

As long as the Nextcloud client is running, ncpin works — extension or not.

## Installation

```sh
git clone <repo> ~/git/ncpin     # or wherever you keep it
cd ~/git/ncpin
./install.sh
```

The installer is idempotent and per Mac:

1. links the `ncpin` CLI into a PATH directory,
2. builds two apps into `/Applications` (**Keep Local** and **Free Up Space**) — that target requires a notarized build, see below,
3. installs two Finder **Quick Actions** (right-click → Quick Actions).

Apps and workflows are fully built and verified in a temporary directory before they are installed
with an atomic replacement. Existing unrelated apps, workflows, or CLI targets with the same name
are never overwritten by default. Use `./install.sh --force` for an intentional takeover.
Since ncpin 1.3.6, all five previous artifacts are retained until installation and app registration
finish. A later failure restores them in reverse order; a failed first installation removes the
new artifacts. If another process replaces a target during rollback, the installer preserves the
backup and reports its path instead of overwriting the changed target.
`./install.sh --uninstall` removes only artifacts with the matching ncpin ownership marker or the
exact ncpin symlink.

Version 1.4.1 (2026-12-27) protects against swapped copy destinations and cleans up interrupted builds. Each release attempt uses its own directory. If the installer reports a recovery path, the next attempt leaves it intact.

The apps and Quick Actions share the same confirmation dialog for freeing up space. Cancel remains the default. Finder now shows English names when Basque is the first preferred language. If a bundle lacks resources for a language, macOS may choose another preferred language for these names.

Version 1.4.0 (2026-12-26) adds English to the apps, Finder Quick Actions, command line and installer. ncpin uses German when German is the first preferred language in macOS and English otherwise. Restart after changing the system language. Existing installations need one update with `./install.sh` to get the bilingual apps and workflows. Their paths on disk still use `Lokal halten` and `Speicher freigeben` so existing links continue to work.

Commands, flags, JSON keys, state values and error codes stay the same in both languages. The JSON `error` field contains a localized message. For scripts, use exit codes and `error_code` where available.

Version 1.3.18 (2026-12-08) preserves unfamiliar files during failed staging and shows the reason for a folder release failure in the macOS app. The latency benchmark also runs on Python 3.7 and 3.8.

Version 1.3.17 (2026-12-07) runs only one release at a time per checkout, restores the previous set of staged bundles if publishing fails, and checks that every folder listing in the latency benchmark contains the expected names.

Version 1.3.16 (2026-12-07) lets “Lokal halten” hand a single file with stale placeholder metadata to Nextcloud for download. “Speicher freigeben” uses the sync journal to recognize a file that has already been renamed and still holds its full contents while the request is pending.

Version 1.3.15 (2026-11-12) preserves replaced staging artifacts during cleanup and supports staging with modern Python versions.

Version 1.3.14 (2026-11-10) makes the two apps confirm that the pin request was submitted, then lets Nextcloud continue in the background. The apps no longer wait for downloads to finish or report a wait timeout while synchronization continues. Validation and submission errors are still shown; the CLI retains `--wait`.

Version 1.3.13 (2026-11-10) cleans up unpublished staging copies after build failures or interruptions, checking directory boundaries and artifact identity again before removal. If a swap has already occurred, a failed build preserves the previous artifact and reports its recovery path.

Version 1.3.12 (2026-11-09) accepts socket sync roots only from newline-terminated `REGISTER_PATH` records. A truncated handshake cannot authorize a parent directory outside the actual sync root.

Version 1.3.11 binds staging writes to the opened output directory and rejects directory changes during a build. Pin actions also accept APFS spelling variants in the configured sync root. Incomplete socket flag fields cannot trigger `toggle`; timeouts must be positive and finite. Folder names retain their suffix in the picker so recursive confirmation applies. Release finalization rejects a directory at the DMG path and preserves the verified image if replacement fails.

Version 1.3.10 keeps each registered sync root tied to its original location and filesystem identity, accepts valid APFS spelling variants, and reads folder lists through a verified directory descriptor. Staging cannot overlap installed artifacts; uninstall rechecks ownership after isolating a target. Quick Actions preserve CLI exit codes, and a failed release build retains the previous DMG.

Version 1.3.9 also handles Unicode case variants that require normalization after case folding. If an installation is interrupted after an atomic swap, the installer detects the completed swap even when the helper is terminated and restores the previous installation, including foreign targets replaced with `--force`.

Version 1.3.8 keeps case-variant requests tied to the requested hardlink, bounds folder sampling by all directory entries, and rolls back interrupted installation swaps.

Version 1.3.7 corrects German app and Quick Action messages, including umlauts in the folder picker.

### Signing, notarization & permissions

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
NCPIN_APPS_DIR=<dir> ./install.sh     # explicitly chosen target, e.g. ~/Applications
```

There are two more entry points, neither of which installs anything:

```sh
./build.sh [target-dir]           # build only → build/ (default)
./release.sh                      # notarized DMG holding the two droplets
./release.sh --no-finder-layout   # skip the Finder window layout (headless)
```

> The DMG carries the two apps only. The Finder right-click Quick Actions and the CLI symlink come from `./install.sh` alone — a disk image cannot populate `~/Library/Services`. The bilingual `README.txt` inside the image explains the difference.

Each app carries its own copy of the `ncpin` CLI inside the bundle
(`Contents/Resources/ncpin`) and resolves it through a bundle-relative path at runtime. No absolute
path of the build machine ends up in a droplet, so the apps keep working after being dragged out of
the DMG onto another Mac or moved somewhere else. A rebuilt CLI reaches an installed app only
through another `./install.sh` run.

The apps validate and submit the request, then confirm the handoff. Nextcloud completes downloads or storage release in the background. To wait for the final state explicitly, use the CLI with `--wait`.

When a single `.nextcloud` file has a stale sync-journal entry, **Keep Local** offers **Download with Nextcloud**. After you confirm, the client downloads the file and may open it in your default app. To change the availability of an entire folder, use the folder’s Availability menu in Nextcloud settings.

- Auto-detected; controlled via `NCPIN_SIGN_ID`, `NOTARY_PROFILE` or the older `NCPIN_NOTARY_PROFILE` (an
  `xcrun notarytool store-credentials` profile), and `NCPIN_NOTARIZE=0` (intentionally sign only,
  e.g. offline).
  An explicitly empty `NCPIN_SIGN_ID` forces local ad-hoc mode without a keychain lookup.
- The toolbar / Quick-Action paths send Apple Events to Finder. On first use macOS asks
  *"… wants to control Finder"* → **Allow** (System Settings → Privacy & Security → Automation).
  The apps carry the `com.apple.security.automation.apple-events` entitlement so the hardened
  runtime permits this; without it macOS blocks the event before even prompting (error `-1743`).

## Command-line use (also for AI agents / scripts)

**This is the primary, headless-friendly path.** Machine-readable output via `--json`, meaningful
exit codes — drivable straight from scripts and agents.

```sh
ncpin local  ~/Nextcloud/Movie.mp4      # fetch locally (hydrate)
ncpin online ~/Nextcloud/Movie.mp4      # free up space (dehydrate)
ncpin toggle ~/Nextcloud/Folder         # toggle (a folder is recursive)
ncpin status ~/Nextcloud/Movie.mp4      # show current state
ncpin doctor                            # check client / transport / sync folders

ncpin local --wait ~/Nextcloud/Movie.mp4 # block until the state is reached
ncpin local --open-with-nextcloud ~/Nextcloud/Movie.mp4 # allow Nextcloud to download and open
ncpin status --json ~/Nextcloud/*.pdf    # JSON per path
```

`local`, `online`, and `toggle` require one or more paths and accept `--wait`/`--timeout`; `status`
requires one or more paths, `list` exactly one, and `doctor` none. Invalid arity or options return
exit 2 before any transport is touched. Options may appear between multiple paths, including when
running with the macOS system Python.

Folder actions include all subfolders. Before freeing folder contents, the CLI prints a recursive-action notice (unless `--json` or `--quiet` is used); apps and Quick Actions ask for confirmation before changing the first selected item. `list` omits names containing line breaks so they cannot become separate picker entries. An unreadable folder returns exit 1.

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

**Most robust (always works, even with a broken Finder subsystem): the droplet.**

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

**When the Finder subsystem is healthy, additionally:**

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
  journal, so ncpin verifies that **first** (against an APFS clone of the journal, since the
  running client keeps the SQLite locked) and refuses with a clear error instead of leaving a
  silently ignored rename behind. A repeated request recognizes a full-content file with
  the suffix as already submitted if its inode, size and modification time match the regular
  file in the journal. `--wait` still waits for the 1-byte placeholder;
- **state:** read directly from the filesystem — a placeholder is `<name>.nextcloud` with exactly
  1 byte (the same heuristic the engine itself uses);
- **sync roots:** taken from the client's `nextcloud.cfg` (folders with `virtualFilesMode=suffix`);
  the same path-boundary checks apply as with the socket transport;
- **folders:** recursed by ncpin itself. Both hydration and dehydration preflight the complete
  tree before the first rename, so one stale journal entry or one not-yet-synced file cannot leave
  an intentionally half-converted folder.

Edge case inherited from the engine: a genuine 1-byte file is indistinguishable from a fresh
placeholder and reports as `online`.

## Tests / latency benchmark

`tests/latency_bench.py` measures the per-call **overhead** (connect + handshake + one state
query, no network) and acts as a regression gate, so future changes can't silently make the
drop→done latency creep back up. Like the droplet apps, the benchmark runs `/usr/bin/python3 -B` with the language set
in advance (English by default, or `NCPIN_LANGUAGE=de` for German). Status checks use JSON.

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

## Multi-Mac

There are no hard-coded user or repository paths: the apps safely embed the installed CLI's actual
path. Run `./install.sh` once per Mac; the active transport is detected dynamically.

## License

MIT — see [LICENSE](LICENSE).
