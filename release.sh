#!/bin/zsh
# release.sh — DMG mit den beiden ncpin-Droplets packen und notarisieren.
#
# Die drei Einstiegspunkte des Projekts trennen bewusst:
#   ./build.sh     baut Droplets und Quick Actions nach build/, mehr nicht
#   ./install.sh   baut und installiert (Apps, Quick Actions, CLI-Symlink)
#   ./release.sh   baut und packt ein DMG — installiert NIE
#
# ⚠ Was das DMG NICHT kann: Es enthält nur die beiden Droplets. Die Quick
# Actions (Rechtsklick-Menü im Finder) und der CLI-Symlink kommen ausschließlich
# über ./install.sh — ein Ordner unter ~/Library/Services lässt sich nicht per
# Drag & Drop aus einem Image befüllen. Das DMG ist damit der bequeme Weg für die
# beiden Apps, kein vollständiger Installer. Die beiliegende README.txt sagt
# das auch dem, der es öffnet.
#
# Zuerst bekommen die Droplets ihr eigenes Notary-Ticket (das erledigt
# install.sh --stage-only), dann das DMG. Ein Ticket allein am Image reicht
# nicht: Wer eine App herauszieht, hätte sonst ein Bundle ohne eigenes.
#
# Voraussetzungen:
#   - "Developer ID Application"-Zertifikat im Schlüsselbund
#   - notarytool-Profil: NOTARY_PROFILE oder `git config ncpin.notaryProfile`
#     (der eingebaute Default ncpin-notary ist nur ein Platzhalter)
#
# Aufruf:
#   ./release.sh                     # vollständiger Lauf
#   ./release.sh --no-finder-layout  # ohne Finder-Fensterlayout (headless)
#
# Letzte Zeile bei Erfolg: RELEASE OK: <pfad-zum-dmg>
set -euo pipefail
cd "${0:A:h}"
source ./tools/language.zsh

FINDER_LAYOUT=1
for arg in "$@"; do
	case "$arg" in
		--no-finder-layout) FINDER_LAYOUT=0 ;;
		-h|--help)
			ncpin_message "Aufruf: ./release.sh [--no-finder-layout]" "Usage: ./release.sh [--no-finder-layout]"
			ncpin_message "Erstellt ein signiertes und notarisiertes DMG mit beiden Apps." \
				"Build and notarize a signed DMG containing both apps."
			ncpin_message "Benötigt eine Developer ID und ein Notary-Profil (NOTARY_PROFILE)." \
				"Requires a Developer ID and a notarization profile (NOTARY_PROFILE)."
			ncpin_message "  --no-finder-layout   Finder-Fenster nicht anordnen" \
				"  --no-finder-layout   skip the Finder window layout"
			exit 0 ;;
		*) ncpin_message "Unbekannte Option: $arg" "Unknown option: $arg" >&2
		   ncpin_message "Aufruf: ./release.sh [--no-finder-layout]" "Usage: ./release.sh [--no-finder-layout]" >&2; exit 2 ;;
	esac
done

# Beide Images und das Staging gehören einem Release-Lauf. Die Sperrdatei
# bleibt bestehen, damit Konkurrenten immer dieselbe Datei sperren.
mkdir -p -- build
RELEASE_LOCK="build/.ncpin-release.lock"
: >> "$RELEASE_LOCK"
zmodload zsh/system
if ! zsystem flock -t 0 -f RELEASE_LOCK_FD "$RELEASE_LOCK"; then
	ncpin_message "FEHLER: Release-Sperre belegt oder nicht verfügbar: $RELEASE_LOCK" \
		"ERROR: release lock is busy or unavailable: $RELEASE_LOCK" >&2
	exit 2
fi

NOTARY_PROFILE="${NOTARY_PROFILE:-}"
if [ -z "$NOTARY_PROFILE" ]; then
	NOTARY_PROFILE="$(git config --local --get ncpin.notaryProfile 2>/dev/null || true)"
fi
: "${NOTARY_PROFILE:=ncpin-notary}"
export NOTARY_PROFILE

# Fail-fast VOR dem Bauen: Ein unbrauchbares Profil erst nach der Notarisierung
# der Droplets zu bemerken, kostet nur Zeit.
#
# Fünf Versuche statt einem: `notarytool history` meldet gelegentlich fälschlich
# „No Keychain password item found", obwohl das Profil da ist (2026-07-26 real
# belegt — Versuch 1 fehlgeschlagen, Versuch 2 sofort ok). Ein einzelner
# Fehlversuch würde sonst einen ganzen Lauf grundlos abbrechen; ein wirklich
# fehlendes Profil scheitert auch nach fünf Versuchen.
notary_profile_works() {
	local attempt
	for attempt in 1 2 3 4 5; do
		xcrun notarytool history --keychain-profile "$NOTARY_PROFILE" >/dev/null 2>&1 && return 0
		sleep 3
	done
	return 1
}
if ! notary_profile_works; then
	ncpin_message "FEHLER: Notary-Profil '$NOTARY_PROFILE' ist auf diesem Mac nicht verwendbar." \
		"ERROR: cannot use the notarization profile '$NOTARY_PROFILE' on this Mac." >&2
	ncpin_message "Über SSH ist der Login-Schlüsselbund gesperrt — dann in einer lokalen" \
		"If the login keychain is locked over SSH," >&2
	ncpin_message "Terminalsitzung erneut versuchen." "try again in a local terminal session." >&2
	exit 2
fi

STAGE=""
STAGE_RECEIPT=""
VOLNAME="ncpin"
DIST="build/dmg"
DMG="$DIST/ncpin.dmg"
RW_DMG="$DIST/ncpin-rw.dmg"
# Zwischenstand mit sprechendem Namen: Signieren, Notarisieren, Stapeln und die
# Gatekeeper-Probe laufen auf DIESER Datei. Erst wenn alles gruen ist, wird sie
# auf den kanonischen Namen umbenannt. Sonst laege nach einem spaeten Fehler ein
# unsigniertes oder abgelehntes Image am regulaeren Releasepfad, und eine
# nachgelagerte Automatisierung hielte es fuer ein fertiges Release.
PARTIAL_DMG="$DIST/ncpin-unfertig.dmg"
mkdir -p -- "$DIST"
if [ -d "$DMG" ]; then
	ncpin_message "FEHLER: Releaseziel ist ein Verzeichnis: $DMG" "ERROR: the release destination is a directory: $DMG" >&2
	exit 2
fi
# Das letzte geprüfte Image bleibt erhalten, bis der neue Lauf vollständig
# erfolgreich ist und es am Ende atomar ersetzt.
rm -f -- "$RW_DMG" "$PARTIAL_DMG"
MOUNT_DIR="/Volumes/$VOLNAME"
# Geraeteknoten (/dev/diskN[sM]) des EIGENEN hdiutil attach. Nur dieses Geraet
# wird je getrennt — niemals blind der Mountpoint: Dort koennte ein fremdes
# Volume gleichen Namens haengen, das ein detach -force mitten im Schreiben
# zwangsweise auswerfen wuerde.
ATTACHED_DEV=""

cleanup() {
	if [ -n "$STAGE" ]; then
		# Ohne Quittung niemals Inhalte löschen. Ein getauschtes Verzeichnis
		# oder zusätzliche Einträge bleiben für die Wiederherstellung erhalten.
		{ { [ -z "$STAGE_RECEIPT" ] || /usr/bin/python3 -B tools/atomic_replace.py --clean-release "$STAGE" "$STAGE_RECEIPT"; } \
			&& rmdir -- "$STAGE" 2>/dev/null; } || ncpin_message "Zwischenstand erhalten unter $STAGE" \
			"Staged files preserved at $STAGE" >&2
	fi
	if [ -n "$ATTACHED_DEV" ]; then
		hdiutil detach "$ATTACHED_DEV" >/dev/null 2>&1 \
			|| hdiutil detach "$ATTACHED_DEV" -force >/dev/null 2>&1 || true
		ATTACHED_DEV=""
	fi
	rm -f -- "$RW_DMG"
	if [ -n "$PARTIAL_DMG" ]; then
		rm -f -- "$PARTIAL_DMG"
	fi
}
trap cleanup EXIT

ncpin_message "=== 1/3 Droplets bauen, signieren, notarisieren ===" "=== 1/3 Build, sign and notarize the apps ==="
# Frühere Wiederherstellungspfade auch bei einem erneuten Versuch erhalten.
STAGE="$(mktemp -d build/release.XXXXXX)"
# Kanal 3 liefert ausschließlich die vom Installer ermittelten Identitäten.
{
	STAGE_RECEIPT="$(NCPIN_RELEASE_RECEIPT=1 ./install.sh --stage-only "$STAGE" 3>&1 1>&4)"
} 4>&1
APPS=("$STAGE/Lokal halten.app" "$STAGE/Speicher freigeben.app")

for app in "${APPS[@]}"; do
	xcrun stapler validate "$app"
done

ncpin_message "=== 2/3 DMG packen ===" "=== 2/3 Create the DMG ==="
# Fail-closed statt detach -force: Haengt unter dem Mountpoint bereits ein
# (moeglicherweise fremdes) Volume, wird es NICHT zwangsgetrennt — abbrechen
# und dem Nutzer das Auswerfen ueberlassen. mount(8) zeigt aufgeloeste Pfade,
# darum beide Schreibweisen pruefen.
if mount | grep -qF " on $MOUNT_DIR (" \
		|| mount | grep -qF " on ${MOUNT_DIR:A} ("; then
	ncpin_message "FEHLER: $MOUNT_DIR ist bereits eingehaengt — bitte zuerst auswerfen." \
		"ERROR: $MOUNT_DIR is already mounted. Eject it first." >&2
	exit 2
fi

# Nur die Apps ins Image — die .workflow-Dateien gehören nach ~/Library/Services
# und wären hier eine Einladung, sie an die falsche Stelle zu ziehen.
PAYLOAD="$(mktemp -d)"
trap 'rm -rf -- "$PAYLOAD"; cleanup' EXIT
for app in "${APPS[@]}"; do
	/usr/bin/ditto "$app" "$PAYLOAD/${app:t}"
done
cat > "$PAYLOAD/README.txt" <<'EOF'
ncpin — Keep Local and Free Up Space for Nextcloud

Drag both apps to Applications. Each app includes its own copy of ncpin.
To add Finder Quick Actions and the ncpin terminal command, run ./install.sh
from the repository. Dragging apps from this image installs only the apps.

Deutsch

ncpin — Droplets für Nextcloud „Lokal halten" / „Speicher freigeben"

Die beiden Apps hier einfach nach /Programme (Applications) ziehen.

Nicht enthalten:
  - die Quick Actions fürs Finder-Rechtsklick-Menü
  - der CLI-Befehl `ncpin` für Terminal und Skripte
    (die Apps selbst bringen die CLI im Bundle mit und laufen ohne sie)

Beides installiert nur ./install.sh aus dem Repository — ein Image kann den
Ordner ~/Library/Services nicht befüllen.
EOF

SIZE=$(( $(du -sm "$PAYLOAD" | cut -f1) + 20 ))
hdiutil create -srcfolder "$PAYLOAD" -volname "$VOLNAME" -fs HFS+ \
	-fsargs "-c c=64,a=16,e=16" -format UDRW -size "${SIZE}m" "$RW_DMG"
# Attach-Ausgabe einfangen und daraus den Geraeteknoten der Zeile mit unserem
# Mountpoint ziehen — alle spaeteren detach-Aufrufe treffen nur dieses Geraet.
# hdiutil meldet den symlink-aufgeloesten Mountpoint (real belegt: /var/... in
# der Ausgabe als /private/var/...), darum gegen beide Schreibweisen matchen.
ATTACH_OUT="$(hdiutil attach "$RW_DMG" -mountpoint "$MOUNT_DIR" -nobrowse -noverify -noautoopen)"
print -r -- "$ATTACH_OUT"
ATTACHED_DEV="$(print -r -- "$ATTACH_OUT" \
	| awk -v m="$MOUNT_DIR" -v r="${MOUNT_DIR:A}" '$NF == m || $NF == r {print $1; exit}')"
if [ -z "$ATTACHED_DEV" ]; then
	# Fail-closed, aber nichts haengen lassen: Das Image IST hier bereits
	# eingebunden. Ohne gemerkten Geraeteknoten wuerde der Exit-Trap es liegen
	# lassen und der Mountpoint jeden Folgelauf blockieren. Der erste
	# /dev/-Eintrag der EIGENEN Attach-Ausgabe gehoert sicher zu diesem Lauf —
	# er wird nur zum Trennen gemerkt, weitergearbeitet wird trotzdem nicht.
	ATTACHED_DEV="$(print -r -- "$ATTACH_OUT" \
		| awk '$1 ~ "^/dev/" {print $1; exit}')"
	ncpin_message "FEHLER: Geraeteknoten des eigenen Attach nicht ermittelbar." \
		"ERROR: could not determine the device for the mounted image." >&2
	exit 1
fi

ln -s /Applications "$MOUNT_DIR/Applications"

# Icon-Positionen setzen. --no-finder-layout überspringt das: Der Schritt öffnet
# ein echtes Finder-Fenster und reißt den Fokus an sich, was headless-Läufe (und
# Läufe neben laufender Arbeit) stört.
if [ "$FINDER_LAYOUT" -eq 1 ]; then
# Finder übernimmt frisch eingehängte Volumes verzögert in sein Objektmodell.
for attempt in {1..20}; do
    osascript -e "tell application \"Finder\" to get name of disk \"$VOLNAME\"" \
        >/dev/null 2>&1 && break
    sleep 0.5
done
osascript <<APPLESCRIPT
tell application "Finder"
  tell disk "$VOLNAME"
    open
    set current view of container window to icon view
    set toolbar visible of container window to false
    set statusbar visible of container window to false
    set the bounds of container window to {200, 120, 820, 560}
    set theViewOptions to the icon view options of container window
    set arrangement of theViewOptions to not arranged
    set icon size of theViewOptions to 112
    set position of item "Lokal halten.app" of container window to {130, 170}
    set position of item "Speicher freigeben.app" of container window to {130, 330}
    set position of item "Applications" of container window to {450, 170}
    try
      set position of item "README.txt" of container window to {450, 330}
    end try
    update without registering applications
    close
  end tell
end tell
APPLESCRIPT
else
	ncpin_message "    (Finder-Layout übersprungen: --no-finder-layout)" "    (Finder layout skipped: --no-finder-layout)"
fi

sync; sleep 2                       # Race: DS_Store-Schreibpuffer vs. detach
# Erst regulaer trennen; -force nur als zweiter Versuch und ausschliesslich
# auf den eigenen, oben ermittelten Geraeteknoten.
hdiutil detach "$ATTACHED_DEV" || { sleep 2; hdiutil detach "$ATTACHED_DEV" -force; }
ATTACHED_DEV=""

hdiutil convert "$RW_DMG" -format UDZO -imagekey zlib-level=9 -o "$PARTIAL_DMG"
rm -f -- "$RW_DMG"

ncpin_message "=== 3/3 DMG signieren, notarisieren, stapeln ===" "=== 3/3 Sign, notarize and staple the DMG ==="
SIGN_ID="${NCPIN_SIGN_ID-}"
if [ -z "${SIGN_ID:-}" ]; then
	SIGN_ID="$(security find-identity -v -p codesigning 2>/dev/null \
		| grep "Developer ID Application" | head -1 | sed -E 's/.*"(.*)".*/\1/' || true)"
fi
if [ -z "$SIGN_ID" ]; then
	ncpin_message "FEHLER: Kein Developer-ID-Zertifikat — ein unsigniertes DMG hat keinen Zweck." \
		"ERROR: signing the DMG requires a Developer ID certificate." >&2
	exit 1
fi
codesign --force --timestamp --sign "$SIGN_ID" "$PARTIAL_DMG"
xcrun notarytool submit "$PARTIAL_DMG" --keychain-profile "$NOTARY_PROFILE" --wait
xcrun stapler staple "$PARTIAL_DMG"
xcrun stapler validate "$PARTIAL_DMG"
spctl --assess --type open --context context:primary-signature -v "$PARTIAL_DMG" 2>&1 | tail -2

# Erst jetzt den kanonischen Namen vergeben: Ab hier ist das Image signiert,
# notarisiert, gestapelt und von Gatekeeper akzeptiert.
FINAL_SRC="$PARTIAL_DMG"
PARTIAL_DMG=""
if ! /usr/bin/python3 -B - "$FINAL_SRC" "$DMG" <<'PY'
import os
import sys

os.replace(sys.argv[1], sys.argv[2])
if not os.path.isfile(sys.argv[2]) or os.path.islink(sys.argv[2]):
    raise RuntimeError("Releaseziel ist keine reguläre DMG-Datei" if os.environ.get("NCPIN_LANGUAGE") == "de"
                       else "The release destination is not a regular DMG file")
PY
then
	ncpin_message "FEHLER: Verschieben nach $DMG fehlgeschlagen. Fertiges Releaseartefakt liegt unter: $FINAL_SRC" \
		"ERROR: could not move the image to $DMG. The finished release is at $FINAL_SRC" >&2
	exit 1
fi

echo "RELEASE OK: $PWD/$DMG"
