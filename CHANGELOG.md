# Changes in the source code

[Deutsch](CHANGELOG.de.md) · [Overview](README.md)

`ncpin --version` shows the version of the program you are running.

## 1.4.2 (2026-12-28)

Both macOS apps include the full MIT license text.

## 1.4.1 (2026-12-27)

The installer protects against swapped copy destinations and cleans up interrupted builds. Each release attempt
uses its own directory. If the installer reports a recovery path, the next attempt leaves it intact.

The apps and Quick Actions share the same confirmation dialog for freeing up space. Cancel remains
the default. Finder now shows English names when Basque is the first preferred language. If a bundle
lacks resources for a language, macOS may choose another preferred language for these names.

## 1.4.0 (2026-12-26)

ncpin adds English to the apps, Finder Quick Actions, command line and installer. ncpin uses German when
German is the first preferred language in macOS and English otherwise. Restart after changing the
system language. Existing installations need one update with `./install.sh` to get the bilingual
apps and workflows. Their paths on disk still use `Lokal halten` and `Speicher freigeben` so
existing links continue to work.

Commands, flags, JSON keys, state values and error codes stay the same in both languages. The JSON
`error` field contains a localized message. For scripts, use exit codes and `error_code` where
available.

## 1.3.18 (2026-12-08)

The installer preserves unfamiliar files during failed staging. The macOS app shows why a request
to free up space for a folder failed. The latency benchmark also runs on Python 3.7 and 3.8.

## 1.3.17 (2026-12-07)

The release script runs only one release at a time per checkout and restores the previous set of
staged bundles if publishing fails. The latency benchmark checks every folder listing against the
expected names.

## 1.3.16 (2026-12-07)

ncpin lets “Lokal halten” hand a single file with stale placeholder metadata to Nextcloud for download.
“Speicher freigeben” uses the sync journal to recognize a file that has already been renamed and
still holds its full contents while the request is pending.

## 1.3.15 (2026-11-12)

The installer preserves replaced staging artifacts during cleanup and supports staging with modern Python versions.

## 1.3.14 (2026-11-10)

ncpin makes the two apps confirm that the pin request was submitted, then lets Nextcloud continue in the
background. The apps no longer wait for downloads to finish or report a wait timeout while
synchronization continues. Validation and submission errors are still shown; the CLI retains
`--wait`.

## 1.3.13 (2026-11-10)

The installer cleans up unpublished staging copies after build failures or interruptions, checking directory
boundaries and artifact identity again before removal. If a swap has already occurred, a failed
build preserves the previous artifact and reports its recovery path.

## 1.3.12 (2026-11-09)

ncpin accepts socket sync roots only from newline-terminated `REGISTER_PATH` records. A truncated
handshake cannot authorize a parent directory outside the actual sync root.

## 1.3.11

The installer binds staging writes to the opened output directory and rejects directory changes during a build.
Pin actions also accept APFS spelling variants in the configured sync root. Incomplete socket flag
fields cannot trigger `toggle`; timeouts must be positive and finite. Folder names retain their
suffix in the picker so recursive confirmation applies. Release finalization rejects a directory at
the DMG path and preserves the verified image if replacement fails.

## 1.3.10

ncpin keeps each registered sync root tied to its original location and filesystem identity, accepts valid
APFS spelling variants, and reads folder lists through a verified directory descriptor. Staging
cannot overlap installed artifacts; uninstall rechecks ownership after isolating a target. Quick
Actions preserve CLI exit codes, and a failed release build retains the previous DMG.

## 1.3.9

ncpin also handles Unicode case variants that require normalization after case folding. If an installation
is interrupted after an atomic swap, the installer detects the completed swap even when the helper
is terminated and restores the previous installation, including foreign targets replaced with
`--force`.

## 1.3.8

ncpin keeps case-variant requests tied to the requested hardlink, bounds folder sampling by all directory
entries, and rolls back interrupted installation swaps.

## 1.3.7

This version corrects German app and Quick Action messages, including umlauts in the folder picker.
