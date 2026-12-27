#!/usr/bin/env python3
"""Schreibt die Finder-Namen und Freigabehinweise vor der Signatur ins Bundle."""

import plistlib
import sys
from pathlib import Path


# Ohne passende Ressource kann macOS bei [eu, de, en] Deutsch wählen.
# Fester Satz statt der auf dem jeweiligen Build-Mac installierten Finder-Sprachen.
BUNDLE_LANGUAGES = """
    ar ca cs da de el en en_AU en_GB es es_419 eu fi fr fr_CA he hi hr hu id it
    ja ko ms nl no pl pt pt_BR pt_PT ro ru sk sl sv th tr uk vi zh_CN zh_HK zh_TW
""".split()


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
    for language in BUNDLE_LANGUAGES:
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
