#!/usr/bin/env python3
"""Schreibt die Finder-Namen und Freigabehinweise vor der Signatur ins Bundle."""

import plistlib
import sys
from pathlib import Path


def localize(bundle, action):
    contents = bundle / "Contents"
    info_path = contents / "Info.plist"
    info = plistlib.loads(info_path.read_bytes())
    service = bundle.suffix == ".workflow"
    english = {"local": "Keep Local", "online": "Free Up Space"}[action]
    if service:
        english += " (Nextcloud)"
        # Der Standardtitel dient zugleich als Schlüssel in ServicesMenu.strings.
        info["NSServices"][0]["NSMenuItem"] = {"default": english}
    info.update(CFBundleDevelopmentRegion="en", LSHasLocalizedDisplayName=True,
                CFBundleName=bundle.stem, CFBundleDisplayName=bundle.stem)
    # Der unübersetzte Anzeigename muss zum Dateinamen passen. Sonst hält
    # Finder das Bundle für vom Nutzer umbenannt und ignoriert die Übersetzung.
    resources = contents / "Resources"
    finder = Path("/System/Library/CoreServices/Finder.app/Contents/Resources")
    # Ohne Eintrag für z.B. Französisch würde macOS in [fr, de, en] Deutsch
    # wählen. Für alle anderen Finder-Sprachen gilt dieselbe englische Fassung.
    languages = {"en", "de"} | {p.stem for p in finder.glob("*.lproj") if p.stem != "Base"}
    for language in sorted(languages):
        directory = resources / (language + ".lproj")
        directory.mkdir(parents=True, exist_ok=True)
        german = language.split("_")[0] == "de"
        name = bundle.stem if german else english
        strings = {"CFBundleName": name, "CFBundleDisplayName": name}
        if service:
            (directory / "ServicesMenu.strings").write_bytes(plistlib.dumps({english: name}))
        else:
            strings["NSAppleEventsUsageDescription"] = (
                "ncpin liest die Auswahl oder den geöffneten Ordner im Finder."
                if german else "ncpin reads your selection or the open folder in Finder.")
            if language == "en":
                info["NSAppleEventsUsageDescription"] = strings["NSAppleEventsUsageDescription"]
        (directory / "InfoPlist.strings").write_bytes(plistlib.dumps(strings))
    info_path.write_bytes(plistlib.dumps(info))


if __name__ == "__main__":
    localize(Path(sys.argv[1]), sys.argv[2])
