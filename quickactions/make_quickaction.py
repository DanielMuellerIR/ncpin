#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Baut eine macOS Quick Action (Finder-Rechtsklick "Schnellaktionen") als
.workflow-Bundle, die ncpin auf die ausgewählten Dateien anwendet.

Eine Quick Action ist im Kern ein Automator-Dokument mit einer einzigen
"Shell-Skript ausführen"-Aktion. macOS zeigt sie im Finder-Kontextmenü, wenn
das Bundle in ~/Library/Services/ liegt und der Service registriert ist.

Aufruf:
  make_quickaction.py <action> <menü-titel> <ncpin-pfad> <ausgabe-bundle>
    action      "local" oder "online"
    menü-titel  Text im Rechtsklick-Menü (z.B. "Lokal halten (Nextcloud)")
    ncpin-pfad  absoluter Pfad zur ncpin-CLI. install.sh übergibt hier die
                Kopie in der INSTALLIERTEN App, nicht die im Repo: Ein
                .workflow-Bundle kann seinen eigenen Ort zur Laufzeit nicht
                ermitteln, braucht also einen absoluten Pfad — und der ins Repo
                wäre der des Build-Macs und damit nach einem Umzug tot.
    ausgabe     Zielpfad des .workflow-Bundles
"""

import os
import plistlib
import subprocess
import sys
from pathlib import Path


def uuid():
    """Zufällige UUID via uuidgen (in Workflow-Skripten kein random verfügbar,
    hier als normales CLI-Tool aber problemlos)."""
    return subprocess.check_output(["/usr/bin/uuidgen"]).decode().strip()


def build(action, title, ncpin, out_bundle):
    # Automator kennt den Ort seines Workflows nicht. Sprachwahl und Texte
    # deshalb einbetten, statt zur Laufzeit Dateien aus dem Repo zu lesen.
    language = (Path(__file__).resolve().parents[1] / "tools/language.zsh").read_text()
    if action == "local":
        note = 'ncpin_message "Download angefordert." "Download requested."'
    else:
        note = 'ncpin_message "Speicherfreigabe angefordert." "Request to free up space submitted."'
    confirmation = ""
    if action == "online":
        dialog = """if (system attribute "NCPIN_LANGUAGE") is "de" then
    set question to "Speicher in ausgewählten Ordnern freigeben?"
    set explanation to "Die Aktion wirkt rekursiv auf Dateien und alle Unterordner. Die Dateien bleiben in Nextcloud erhalten und müssen vor der nächsten lokalen Nutzung erneut heruntergeladen werden."
    set cancelLabel to "Abbrechen"
    set releaseLabel to "Speicher freigeben"
else
    set question to "Free up space in the selected folders?"
    set explanation to "This affects all files and subfolders. The files will remain in Nextcloud. You’ll need to download them again to use them locally."
    set cancelLabel to "Cancel"
    set releaseLabel to "Free Up Space"
end if
try
    display dialog (question & return & return & explanation) with title releaseLabel buttons {cancelLabel, releaseLabel} default button cancelLabel cancel button cancelLabel with icon caution
    return "confirm"
on error number -128
    return "cancel"
end try"""
        confirmation = """
for selected in "$@"; do
    if [ -d "$selected" ]; then
        confirmed=$(/usr/bin/osascript -e %s) || exit 1
        [ "$confirmed" = "confirm" ] || exit 0
        break
    fi
done
""" % _q(dialog)
    # Nur feste Meldungen und der numerische Exit-Code gelangen in AppleScript.
    command = r"""#!/bin/zsh
%s
ncpin=%s
if [ ! -f "$ncpin" ] || [ ! -r "$ncpin" ]; then
    note=$(ncpin_message "Die zugehörige App fehlt — bitte ncpin neu installieren." "The app is missing. Please reinstall ncpin.")
    /usr/bin/osascript -e "display notification \"$note\" with title \"ncpin\""
    exit 1
fi
%s
/usr/bin/python3 -B "$ncpin" %s "$@"
rc=$?
if [ $rc -eq 0 ]; then
    note=$(%s)
    /usr/bin/osascript -e "display notification \"$note\" with title \"Nextcloud\""
else
    note=$(ncpin_message "Fehler (Code $rc)" "Error (code $rc)")
    /usr/bin/osascript -e "display notification \"$note\" with title \"ncpin\""
fi
exit "$rc"
""" % (language, _q(ncpin), confirmation, action, note)

    in_uuid, out_uuid, act_uuid = uuid(), uuid(), uuid()

    # --- document.wflow: das Automator-Dokument -----------------------------
    action_dict = {
        "action": {
            "AMAccepts": {
                "Container": "List",
                "Optional": False,
                "Types": ["com.apple.cocoa.path"],
            },
            "AMActionVersion": "2.0.3",
            "AMApplication": ["Automator"],
            "AMParameterProperties": {
                "COMMAND_STRING": {},
                "CheckedForUserDefaultShell": {},
                "inputMethod": {},
                "shell": {},
                "source": {},
            },
            "AMProvides": {
                "Container": "List",
                "Types": ["com.apple.cocoa.path"],
            },
            "ActionBundlePath": "/System/Library/Automator/Run Shell Script.action",
            "ActionName": "Run Shell Script",
            "ActionParameters": {
                "COMMAND_STRING": command,
                "CheckedForUserDefaultShell": True,
                "inputMethod": 1,           # 1 = Eingabe als Argumente ($@)
                "shell": "/bin/zsh",
                "source": "",
            },
            "BundleIdentifier": "com.apple.RunShellScript",
            "CFBundleVersion": "2.0.3",
            "CanShowSelectedItemsWhenRun": False,
            "CanShowWhenRun": True,
            "Category": ["AMCategoryUtilities"],
            "Class Name": "RunShellScriptAction",
            "InputUUID": in_uuid,
            "Keywords": ["Shell", "Script", "Command", "Run", "Unix"],
            "OutputUUID": out_uuid,
            "UUID": act_uuid,
            "UnlocalizedApplications": ["Automator"],
            "arguments": {
                "0": {
                    "default value": 0,
                    "name": "inputMethod",
                    "required": "0",
                    "type": "0",
                    "uuid": "0",
                },
                "1": {
                    "default value": "",
                    "name": "source",
                    "required": "0",
                    "type": "0",
                    "uuid": "1",
                },
                "2": {
                    "default value": False,
                    "name": "CheckedForUserDefaultShell",
                    "required": "0",
                    "type": "0",
                    "uuid": "2",
                },
                "3": {
                    "default value": "",
                    "name": "COMMAND_STRING",
                    "required": "0",
                    "type": "0",
                    "uuid": "3",
                },
                "4": {
                    "default value": "/bin/sh",
                    "name": "shell",
                    "required": "0",
                    "type": "0",
                    "uuid": "4",
                },
            },
            "isViewVisible": 1,
            "location": "309.000000:253.000000",
            "nibPath": "/System/Library/Automator/Run Shell Script.action/Contents/Resources/main.nib",
        },
        "isViewVisible": 1,
    }

    wflow = {
        "AMApplicationBuild": "528",
        "AMApplicationVersion": "2.10",
        "AMDocumentVersion": "2",
        "actions": [action_dict],
        "connectors": {},
        "workflowMetaData": {
            "applicationBundleIDsByPath": {},
            "applicationPaths": [],
            "inputTypeIdentifier": "com.apple.Automator.fileSystemObject",
            "outputTypeIdentifier": "com.apple.Automator.nothing",
            # presentationMode ist eine Bitmaske, WO die Aktion erscheint.
            # 15 (=8+4+2+1) inkl. Bit "4" = Finder-Schnellaktionen mit eigenem
            # Namen. 11 (=8+2+1, ohne "4") landet im generischen
            # "Shell-Skript ausfuehren" — genau das wollen wir nicht.
            "presentationMode": 15,
            "processesInput": False,
            "serviceApplicationBundleID": "com.apple.finder",
            "serviceApplicationPath": "/System/Library/CoreServices/Finder.app",
            "serviceInputTypeIdentifier": "com.apple.Automator.fileSystemObject",
            "serviceOutputTypeIdentifier": "com.apple.Automator.nothing",
            "serviceProcessesInput": 0,
            "systemImageName": "NSActionTemplate",
            "useAutomaticInputType": 0,
            "workflowTypeIdentifier": "com.apple.Automator.servicesMenu",
        },
    }

    # --- Info.plist: meldet den Service im System an ------------------------
    info = {
        "NCPINOwnerIdentifier": "com.ethermac.ncpin.quickaction.%s" % action,
        "NSServices": [
            {
                # Icon + Hintergrundfarbe wie bei funktionierenden Quick Actions
                # (z.B. PeaZip) — sonst zeigt der Finder die Aktion nicht sauber.
                "NSBackgroundColorName": "background",
                "NSIconName": "NSTouchBarHome",
                "NSMenuItem": {"default": title},
                "NSMessage": "runWorkflowAsService",
                "NSRequiredContext": {"NSApplicationIdentifier": "com.apple.finder"},
                "NSSendFileTypes": ["public.item"],
            }
        ],
    }

    # --- Bundle schreiben ---------------------------------------------------
    contents = os.path.join(out_bundle, "Contents")
    os.makedirs(contents, exist_ok=True)
    with open(os.path.join(contents, "document.wflow"), "wb") as f:
        plistlib.dump(wflow, f)
    with open(os.path.join(contents, "Info.plist"), "wb") as f:
        plistlib.dump(info, f)
    print(out_bundle)


def _q(s):
    """Pfad fürs Shell-Skript quoten (einfache Anführungszeichen sicher)."""
    return "'" + s.replace("'", "'\\''") + "'"


if __name__ == "__main__":
    if len(sys.argv) != 5:
        sys.stderr.write(__doc__ if os.environ.get("NCPIN_LANGUAGE") == "de" else
                         "Usage: make_quickaction.py <action> <menu title> <ncpin path> <output bundle>\n")
        sys.exit(2)
    build(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4])
