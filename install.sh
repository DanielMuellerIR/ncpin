#!/bin/zsh
# install.sh — ncpin auf diesem Mac sicher und idempotent einrichten.
#
# Alle Artefakte werden zuerst in einem Temp-Verzeichnis vollstaendig gebaut,
# markiert, signiert und gegebenenfalls notarisiert. Erst danach ersetzt der
# Installer bereits als ncpin-eigen verifizierte Ziele atomar.

set -euo pipefail

REPO="${0:A:h}"
source "$REPO/tools/language.zsh"
NCPIN="$REPO/ncpin"
# Ziel ist seit 2026-07-26 /Applications statt ~/Applications: ein Ort für alle
# eigenen Apps, und dort liegen ausschließlich Bundles mit Notary-Ticket. Das ist
# keine bloße Zusage: Ohne angeheftetes Ticket bricht der Installer ab, statt dort
# einen Ad-hoc-Build abzulegen (siehe target_needs_notary_ticket).
# ~/Applications wurde dabei geräumt — wer es dennoch braucht, setzt NCPIN_APPS_DIR.
APPS="${NCPIN_APPS_DIR:-/Applications}"
# NCPIN_APPS_DIR darf relativ gesetzt sein, der Pfad muss aber absolut werden:
# Die Quick Actions bekommen den App-Pfad fest eingebaut, und Automator loest
# einen relativen Pfad spaeter gegen ein ANDERES Arbeitsverzeichnis auf — die
# App waere korrekt installiert und die Quick Action trotzdem tot. :a macht
# absolut, ohne Symlinks aufzuloesen (das erledigt is_protected_dir separat).
APPS="${APPS:a}"
SVC="${NCPIN_SERVICES_DIR:-$HOME/Library/Services}"
SVC="${SVC:a}"
LINKDIR_OVERRIDE="${NCPIN_LINK_DIR:-}"
APP1="$APPS/Lokal halten.app"
APP2="$APPS/Speicher freigeben.app"
QA1="$SVC/Lokal halten (Nextcloud).workflow"
QA2="$SVC/Speicher freigeben (Nextcloud).workflow"
BUNDLE_BASE="com.ethermac.ncpin"
QA_BASE="com.ethermac.ncpin.quickaction"
FORCE=0
UNINSTALL=0

STAGE_ONLY=0
STAGE_DIR=""

usage() {
	if [[ "$NCPIN_LANGUAGE" == en ]]; then
		cat <<'EOF'
Usage: ./install.sh [--force] [--uninstall] [--stage-only <dir>] [--help]

  --force            replace unrelated items at installation targets
  --uninstall        remove only items verified as installed by ncpin
  --stage-only <dir> build and sign the apps and Quick Actions, notarize the
                     apps if possible, and put the results in <dir> without
                     installing them. Used by build.sh and release.sh.
                     Cannot be combined with --uninstall.
EOF
		return
	fi
	cat <<'EOF'
Aufruf: ./install.sh [--force] [--uninstall] [--stage-only <dir>] [--help]

  --force            fremde Kollisionen bei der Installation bewusst ersetzen
  --uninstall        nur nachweislich von ncpin installierte Artefakte entfernen
  --stage-only <dir> Droplets und Quick Actions nur bauen (signiert und, wenn
                     moeglich, notarisiert) und nach <dir> legen — nichts
                     installieren. Unterbau von build.sh und release.sh.
                     Nicht mit --uninstall kombinierbar.
EOF
}

while [ $# -gt 0 ]; do
	case "$1" in
		--force) FORCE=1 ;;
		--uninstall) UNINSTALL=1 ;;
		--stage-only)
			STAGE_ONLY=1
			shift
			STAGE_DIR="${1:-}"
			[ -n "$STAGE_DIR" ] || { ncpin_message "--stage-only braucht ein Zielverzeichnis" "--stage-only requires a destination directory" >&2; exit 2 ; }
			;;
		-h|--help) usage; exit 0 ;;
		*) ncpin_message "Unbekannte Option: $1" "Unknown option: $1" >&2; usage >&2; exit 2 ;;
	esac
	shift
done

# Betriebsarten schliessen sich aus: "nur bauen" darf niemals nebenbei eine
# Installation entfernen. Vor jedem Zielzugriff mit Aufruffehler ablehnen.
if [ "$UNINSTALL" -eq 1 ] && [ "$STAGE_ONLY" -eq 1 ]; then
	ncpin_message "--uninstall und --stage-only schliessen sich aus." "--uninstall and --stage-only cannot be combined." >&2
	usage >&2
	exit 2
fi

path_exists() {
	[ -e "$1" ] || [ -L "$1" ]
}

plist_owner() {
	local artifact="$1"
	/usr/libexec/PlistBuddy -c "Print :NCPINOwnerIdentifier" \
		"$artifact/Contents/Info.plist" 2>/dev/null || true
}

# Ein Verzeichnis-SYMLINK ist kein eigener Baum: PlistBuddy wuerde ihm zum
# Besitzmarker des Zielbundles folgen, und ein fremder Symlink auf ein
# markiertes ncpin-Bundle gaelte dann als ncpin-eigen — Installation und
# Uninstall duerften ihn ohne --force entfernen. Deshalb erst -L ausschliessen.
is_owned_tree() {
	[ ! -L "$1" ] && [ -d "$1" ] && [ "$(plist_owner "$1")" = "$2" ]
}

is_owned_link() {
	[ -L "$1" ] && [ "$(readlink "$1")" = "$NCPIN" ]
}

remove_owned_tree() {
	local target="$1" owner="$2" result=0
	if ! path_exists "$target"; then return; fi
	/usr/bin/python3 "$REPO/tools/atomic_replace.py" --remove-tree "$target" "$owner" || result=$?
	if [ "$result" -eq 0 ]; then
		ncpin_message "  entfernt: $target" "  removed: $target"
	elif [ "$result" -eq 3 ]; then
		ncpin_message "  uebersprungen (nicht als ncpin-eigen markiert): $target" \
			"  skipped (not marked as owned by ncpin): $target" >&2
	else
		return "$result"
	fi
}

remove_owned_link() {
	local target="$1" result=0
	if ! path_exists "$target"; then return; fi
	/usr/bin/python3 "$REPO/tools/atomic_replace.py" --remove-link "$target" "$NCPIN" || result=$?
	if [ "$result" -eq 0 ]; then
		ncpin_message "  Symlink entfernt: $target" "  symlink removed: $target"
	elif [ "$result" -eq 3 ]; then
		ncpin_message "  uebersprungen (fremdes CLI-Ziel): $target" "  skipped (unrelated CLI target): $target" >&2
	else
		return "$result"
	fi
}

uninstall() {
	ncpin_message "Entferne ncpin-Integration…" "Removing ncpin integration…"
	remove_owned_tree "$APP1" "$BUNDLE_BASE.local"
	remove_owned_tree "$APP2" "$BUNDLE_BASE.online"
	remove_owned_tree "$QA1" "$QA_BASE.local"
	remove_owned_tree "$QA2" "$QA_BASE.online"
	if [ -n "$LINKDIR_OVERRIDE" ]; then
		remove_owned_link "$LINKDIR_OVERRIDE/ncpin"
	fi
	for directory in "$HOME/bin" "$HOME/.local/bin" "/usr/local/bin"; do
		remove_owned_link "$directory/ncpin"
	done
	if [ "${NCPIN_SKIP_REGISTRATION:-0}" != "1" ]; then
		tccutil reset AppleEvents "$BUNDLE_BASE.local" 2>/dev/null || true
		tccutil reset AppleEvents "$BUNDLE_BASE.online" 2>/dev/null || true
		/System/Library/CoreServices/pbs -update 2>/dev/null || true
	fi
	ncpin_message "Fertig. (Die CLI im Repo bleibt erhalten.)" "Done. The CLI remains in the repository."
}

if [ "$UNINSTALL" -eq 1 ]; then
	uninstall
	exit 0
fi

[ -x "$NCPIN" ] || { ncpin_message "ncpin ist nicht ausfuehrbar: $NCPIN" "ncpin is not executable: $NCPIN" >&2; exit 1; }

# Ersten beschreibbaren PATH-Ordner verwenden; Tests duerfen ein isoliertes Ziel
# explizit vorgeben, damit niemals /usr/local/bin beruehrt wird.
if [ -n "$LINKDIR_OVERRIDE" ]; then
	LINKDIR="$LINKDIR_OVERRIDE"
else
	LINKDIR=""
	for directory in "/usr/local/bin" "$HOME/.local/bin" "$HOME/bin"; do
		if [ -d "$directory" ] && [ -w "$directory" ]; then
			LINKDIR="$directory"
			break
		fi
	done
	[ -n "$LINKDIR" ] || LINKDIR="$HOME/bin"
fi
LINKDIR="${LINKDIR:a}"
LINK="$LINKDIR/ncpin"

assert_replaceable_tree() {
	local target="$1" owner="$2"
	if ! path_exists "$target" || is_owned_tree "$target" "$owner"; then return; fi
	if [ "$FORCE" -eq 1 ]; then
		ncpin_message "WARNUNG: --force ersetzt fremdes Ziel: $target" \
			"WARNING: --force will replace an unrelated item: $target" >&2
		return
	fi
	ncpin_message "Kollision: $target ist nicht als ncpin-eigen markiert." \
		"Conflict: $target is not marked as owned by ncpin." >&2
	ncpin_message "Mit --force bewusst ersetzen oder Ziel manuell umbenennen." \
		"Rename it manually or use --force to replace it." >&2
	exit 1
}

assert_replaceable_link() {
	local target="$1"
	if ! path_exists "$target" || is_owned_link "$target"; then return; fi
	if [ "$FORCE" -eq 1 ]; then
		ncpin_message "WARNUNG: --force ersetzt fremdes CLI-Ziel: $target" \
			"WARNING: --force will replace an unrelated CLI target: $target" >&2
		return
	fi
	ncpin_message "Kollision: $target gehoert nicht dieser ncpin-Installation." \
		"Conflict: $target does not belong to this ncpin installation." >&2
	exit 1
}

# Explizit gesetztes leeres NCPIN_SIGN_ID bedeutet lokaler Ad-hoc-Fallback und
# verhindert auch in Tests jeden Keychain-Zugriff. Nur wenn die Variable fehlt,
# wird automatisch nach einer Developer ID gesucht.
if [ "${NCPIN_SIGN_ID+x}" = "x" ]; then
	SIGN_ID="$NCPIN_SIGN_ID"
else
	SIGN_ID="$(security find-identity -v -p codesigning 2>/dev/null \
		| grep "Developer ID Application" | head -1 | sed -E 's/.*"(.*)".*/\1/' || true)"
fi
# Profilname: Umgebung schlaegt clone-lokale Git-Konfiguration, dann ein
# generischer Platzhalter-Default. Der Default existiert typischerweise nicht
# als Keychain-Profil — der Profil-Vorabcheck bricht dann frueh und klar ab.
# Den eigenen Profilnamen deshalb per Umgebung setzen oder einmal pro Clone
# hinterlegen: git config ncpin.notaryProfile <profilname>.
# NCPIN_NOTARY_PROFILE bleibt als Alias bestehen.
NOTARY_PROFILE="${NCPIN_NOTARY_PROFILE:-${NOTARY_PROFILE:-}}"
if [ -z "$NOTARY_PROFILE" ]; then
	NOTARY_PROFILE="$(git -C "$REPO" config --local --get ncpin.notaryProfile 2>/dev/null || true)"
fi
: "${NOTARY_PROFILE:=ncpin-notary}"
NOTARIZE="${NCPIN_NOTARIZE:-1}"
case "$NOTARIZE" in 0|1) ;; *) ncpin_message "NCPIN_NOTARIZE muss 0 oder 1 sein" "NCPIN_NOTARIZE must be 0 or 1" >&2; exit 2 ;; esac

# In /Applications liegen ausschliesslich Bundles mit angeheftetem
# Notary-Ticket. Ein ad-hoc oder nur signierter Build darf dort nie landen —
# lieber gar nicht installieren als unnotarisiert.
PROTECTED_APPS="/Applications"

dir_identity() {  # $1 = Pfad -> "geraetenummer:inode" oder leer
	/usr/bin/stat -f '%d:%i' "$1" 2>/dev/null || true
}

is_protected_dir() {  # $1 = zu pruefendes Verzeichnis
	# :A macht den Pfad absolut und loest Symlinks auf, damit weder ein
	# relatives Ziel noch ein Umweg ueber einen Symlink die Regel umgeht.
	case "${1:A}" in
		$PROTECTED_APPS|$PROTECTED_APPS/*) return 0 ;;
	esac
	# Der Name allein genuegt nicht: /Applications und
	# /System/Volumes/Data/Applications sind auf macOS ueber einen Firmlink
	# DASSELBE Verzeichnis (gleiche Geraete- und Inode-Nummer), und :A loest
	# einen Firmlink nicht auf. Deshalb zusaetzlich die Identitaet vergleichen,
	# und zwar fuer das Ziel selbst und jeden vorhandenen Vorfahren — sonst
	# rutschte ein Unterordner unter dem zweiten Namen durch.
	local protected probe parent
	protected="$(dir_identity "$PROTECTED_APPS")"
	if [ -z "$protected" ]; then
		if [ -e "$PROTECTED_APPS" ]; then
			ncpin_message "FEHLER: Identitaet von $PROTECTED_APPS konnte nicht ermittelt werden." \
				"ERROR: cannot determine the identity of $PROTECTED_APPS." >&2
			exit 2
		fi
		return 1
	fi
	probe="${1:A}"
	while [ -n "$probe" ] && [ "$probe" != "/" ]; do
		if [ "$(dir_identity "$probe")" = "$protected" ]; then return 0; fi
		parent="${probe:h}"
		if [ "$parent" = "$probe" ]; then break; fi
		probe="$parent"
	done
	return 1
}

reject_if_protected() {  # $1 = Pfad, $2/$3 = Hinweistext (DE/EN)
	local ziel="$1"
	if is_protected_dir "$ziel"; then
		ncpin_message "$2" "$3" >&2
		exit 2
	fi
}

target_needs_notary_ticket() {
	is_protected_dir "$APPS"
}

reject_stage_install_overlap() {
	local installed output installed_entry output_entry PROTECTED_APPS
	for installed in "$APP1" "$APP2" "$QA1" "$QA2" "$LINK"; do
		installed_entry="${installed:h:A}/${installed:t}"
		for output in "$STAGE_DIR/Lokal halten.app" "$STAGE_DIR/Speicher freigeben.app" \
				"$STAGE_DIR/Lokal halten (Nextcloud).workflow" "$STAGE_DIR/Speicher freigeben (Nextcloud).workflow"; do
			output_entry="${output:h:A}/${output:t}"
			# Den CLI-Link als Eintrag schützen, nicht nur sein dereferenziertes Ziel.
			if [[ "$output_entry/" == "$installed_entry/"* || "$installed_entry/" == "$output_entry/"* ]]; then
				ncpin_message "FEHLER: --stage-only überschneidet sich mit Installationsziel $installed." \
					"ERROR: --stage-only overlaps with the installation target $installed." >&2
				exit 2
			fi
			PROTECTED_APPS="${installed:A}"
			if is_protected_dir "$output"; then
				ncpin_message "FEHLER: --stage-only überschneidet sich mit Installationsziel $installed." \
					"ERROR: --stage-only overlaps with the installation target $installed." >&2
				exit 2
			fi
			PROTECTED_APPS="${output:A}"
			if is_protected_dir "$installed"; then
				ncpin_message "FEHLER: --stage-only überschneidet sich mit Installationsziel $installed." \
					"ERROR: --stage-only overlaps with the installation target $installed." >&2
				exit 2
			fi
		done
	done
}

# --stage-only baut nur heraus: Es prueft weder Ticket noch Kollision und
# ersetzt am Zielort gleichnamige Artefakte. Genau deshalb darf es
# nie ins geschuetzte Verzeichnis schreiben — sonst waere "./build.sh
# /Applications" ein Weg an beiden Schranken vorbei.
if [ "$STAGE_ONLY" -eq 1 ]; then
	reject_if_protected "$STAGE_DIR" \
"FEHLER: --stage-only darf nicht nach $STAGE_DIR bauen.
Dort liegen ausschliesslich installierte, notarisierte Bundles.
Stattdessen:
  ./build.sh                          # baut nach build/ im Projektordner
  ./install.sh                        # installiert notarisiert nach $APPS" \
"ERROR: --stage-only cannot build in $STAGE_DIR.
Only installed, notarized bundles are allowed there.
Use ./build.sh to build in the project’s build/ directory or ./install.sh to install notarized apps in $APPS."
	reject_stage_install_overlap
fi

# Das Notary-Gate haengt allein an $APPS. Ohne diese Pruefung fuehren
# NCPIN_SERVICES_DIR und NCPIN_LINK_DIR daran vorbei: Ein Quick-Action-Bundle
# und der CLI-Symlink sind keine notarisierten App-Bundles und haben in
# /Applications deshalb nichts verloren — egal ueber welchen der beiden
# macOS-Namen dieses Verzeichnis angesprochen wird.
if [ "$STAGE_ONLY" -eq 0 ]; then
	for ziel in "$SVC" "$LINKDIR"; do
		reject_if_protected "$ziel" \
"FEHLER: $ziel liegt in /Applications ($PROTECTED_APPS).
Dort liegen ausschliesslich notarisierte App-Bundles;
Quick Actions und der CLI-Symlink gehoeren woandershin.
Stattdessen NCPIN_SERVICES_DIR bzw. NCPIN_LINK_DIR auf ein
eigenes Verzeichnis setzen (Standard: ~/Library/Services)." \
"ERROR: $ziel is inside /Applications ($PROTECTED_APPS).
Only notarized app bundles are allowed there. Choose another location for Quick Actions and the CLI symlink.
Set NCPIN_SERVICES_DIR or NCPIN_LINK_DIR to a separate directory."
	done
fi

# Fail-closed und bewusst VOR der Kollisionspruefung: Wer ohne Zertifikat nach
# /Applications installieren will, soll genau das erklaert bekommen und nicht
# zuerst eine Kollisionsmeldung sehen. Bis hier wurde kein Ziel angefasst.
if [ "$STAGE_ONLY" -eq 0 ] && target_needs_notary_ticket; then
	if [ -z "$SIGN_ID" ] || [ "$NOTARIZE" != "1" ]; then
		if [ -z "$SIGN_ID" ]; then
			ncpin_message "FEHLER: Kein Developer-ID-Zertifikat — ein ad-hoc signiertes Bundle darf nicht nach $APPS." \
				"ERROR: no Developer ID certificate. Cannot install an ad hoc signed bundle in $APPS." >&2
		else
			ncpin_message "FEHLER: NCPIN_NOTARIZE=0 — ein unnotarisiertes Bundle darf nicht nach $APPS." \
				"ERROR: NCPIN_NOTARIZE=0. Cannot install an unnotarized bundle in $APPS." >&2
		fi
		ncpin_message "Dort liegen ausschliesslich Bundles mit angeheftetem Notary-Ticket." \
			"Only bundles with a stapled notarization ticket are allowed there." >&2
		ncpin_message "Stattdessen:" "Other options:" >&2
		ncpin_message "  ./build.sh                          # nur bauen, Apps bleiben im Projektordner build/" \
			"  ./build.sh                          # build apps in the project’s build/ directory" >&2
		ncpin_message "  NCPIN_APPS_DIR=<ziel> ./install.sh  # ausdruecklich gewaehltes anderes Ziel" \
			"  NCPIN_APPS_DIR=<dir> ./install.sh   # choose a different installation directory" >&2
		exit 2
	fi
fi

# Kollisionen vor dem teuren Build erkennen. Bis hier wurde kein Ziel veraendert.
# Bei --stage-only entfaellt das: Dieser Weg fasst kein Installationsziel an, und
# ein fremdes ~/Applications/Lokal halten.app duerfte den Build nicht blockieren.
if [ "$STAGE_ONLY" -eq 0 ]; then
	assert_replaceable_tree "$APP1" "$BUNDLE_BASE.local"
	assert_replaceable_tree "$APP2" "$BUNDLE_BASE.online"
	assert_replaceable_tree "$QA1" "$QA_BASE.local"
	assert_replaceable_tree "$QA2" "$QA_BASE.online"
	assert_replaceable_link "$LINK"
fi

BUILD="$(mktemp -d "${TMPDIR:-/tmp}/ncpin-install.XXXXXX")"
typeset -a TX_DEST TX_STAGE TX_NEW_ID TX_OLD_ID
TX_COMMITTED=0
TX_SWAPPING=0
TX_ABORT=0

artifact_identity() {
	/usr/bin/stat -f '%d:%i' "$1" 2>/dev/null || true
}

remember_swap() {
	TX_DEST+=("$1")
	TX_STAGE+=("$2")
	TX_NEW_ID+=("$3")
	TX_OLD_ID+=("$4")
}

finish_install() {
	local result=$? index destination stage new_id old_id
	trap - EXIT ZERR
	# Auch exit aus einer spaeten Kollisionspruefung muss fruehere Ziele
	# zurueckrollen. Fremde Ersetzungen inzwischen nicht ueberschreiben.
	for (( index=${#TX_DEST}; index>=1; index-- )); do
		destination="${TX_DEST[$index]}"
		stage="${TX_STAGE[$index]}"
		new_id="${TX_NEW_ID[$index]}"
		old_id="${TX_OLD_ID[$index]}"
		if [ "$TX_COMMITTED" -eq 1 ]; then
			if [ -n "$old_id" ] && [ "$(artifact_identity "$stage")" = "$old_id" ]; then
				remove_stage "$stage" || result=1
			fi
			continue
		fi
		if [ -z "$new_id" ] || [ "$(artifact_identity "$destination")" != "$new_id" ] \
				|| [ "$(artifact_identity "$stage")" != "$old_id" ]; then
			ncpin_message "FEHLER: Rollback durch veraendertes Ziel blockiert: $destination; Altstand: $stage" \
				"ERROR: target changed, blocking rollback: $destination. Previous version: $stage" >&2
			result=1
			continue
		fi
		if [ -n "$old_id" ]; then
			if ! /usr/bin/python3 "$REPO/tools/atomic_replace.py" "$destination" "$stage"; then
				ncpin_message "FEHLER: Rollback fehlgeschlagen: $destination; Altstand: $stage" \
					"ERROR: rollback failed: $destination. Previous version: $stage" >&2
				result=1
				continue
			fi
			# Ein zweiter Austausch waehrend des Ruecktauschs darf kein
			# fremdes Artefakt in der anschliessenden Bereinigung vernichten.
			if [ "$(artifact_identity "$stage")" != "$new_id" ]; then
				ncpin_message "FEHLER: Fremdes Artefakt beim Rollback erhalten: $stage" \
					"ERROR: preserved unrelated item during rollback: $stage" >&2
				result=1
				continue
			fi
			remove_stage "$stage" || result=1
		else
			remove_stage "$destination" || result=1
		fi
	done
	rm -rf -- "$BUILD"
	exit "$result"
}
# zsh fuehrt EXIT bei errexit aus einer Funktion nicht automatisch aus.
# ZERR sorgt auch dort fuer die gemeinsame Rueckabwicklung.
trap finish_install EXIT ZERR
# Signale im kurzen Swap-Fenster erst nach Eintrag in das Rollback-Journal
# ausführen. Sonst ist der bereits eingesetzte neue Stand dem Trap unbekannt.
request_abort() {
    if [ "$TX_SWAPPING" -eq 1 ]; then
        TX_ABORT="$1"
    else
        exit "$1"
    fi
}
end_swap() {
    TX_SWAPPING=0
    if [ "$TX_ABORT" -ne 0 ]; then exit "$TX_ABORT"; fi
}
trap 'request_abort 130' INT
trap 'request_abort 143' TERM HUP
BUILD_APPS="$BUILD/apps"
BUILD_SERVICES="$BUILD/services"
mkdir -p "$BUILD_APPS" "$BUILD_SERVICES"
BUILT_APP1="$BUILD_APPS/Lokal halten.app"
BUILT_APP2="$BUILD_APPS/Speicher freigeben.app"
BUILT_QA1="$BUILD_SERVICES/Lokal halten (Nextcloud).workflow"
BUILT_QA2="$BUILD_SERVICES/Speicher freigeben (Nextcloud).workflow"
TMPL="$REPO/apps/ncpin-app.applescript.tmpl"

build_app() {  # $1=action $2=label $3=app-pfad $4=bundle-id
	local action="$1" label="$2" app="$3" bundle_id="$4"
	local source="$BUILD/$action.applescript" app_exec icns
	/usr/bin/python3 "$REPO/apps/render_applescript.py" \
		"$TMPL" "$action" "$label" "$source"
	/usr/bin/osacompile -o "$app" "$source"
	/usr/libexec/PlistBuddy -c "Set :CFBundleIdentifier $bundle_id" \
		"$app/Contents/Info.plist" 2>/dev/null \
		|| /usr/libexec/PlistBuddy -c "Add :CFBundleIdentifier string $bundle_id" \
			"$app/Contents/Info.plist"
	/usr/libexec/PlistBuddy -c "Add :NCPINOwnerIdentifier string $bundle_id" \
		"$app/Contents/Info.plist"

	if [ -f "$REPO/apps/icons/$action.png" ]; then
		icns="$BUILD/$action.icns"
		"$REPO/apps/png2icns.sh" "$REPO/apps/icons/$action.png" "$icns" >/dev/null
		cp -f "$icns" "$app/Contents/Resources/droplet.icns"
		rm -f "$app/Contents/Resources/Assets.car"
		/usr/libexec/PlistBuddy -c "Delete :CFBundleIconName" \
			"$app/Contents/Info.plist" 2>/dev/null || true
		touch "$app"
	fi

	app_exec="$(basename "$app" .app)"
	mv "$app/Contents/MacOS/droplet" "$app/Contents/MacOS/$app_exec"
	/usr/libexec/PlistBuddy -c "Set :CFBundleExecutable $app_exec" \
		"$app/Contents/Info.plist"

	# Die CLI wandert als Kopie MIT ins Bundle. Das Droplet loest sie zur Laufzeit
	# ueber das eigene Bundle auf (siehe ncpinPath in der AppleScript-Vorlage), es
	# steht also kein absoluter Pfad dieses Macs in der App. Nur so ist ein aus dem
	# DMG gezogenes Droplet auf einem fremden Mac ueberhaupt funktionsfaehig.
	# Zwingend VOR dem Signieren: Signieren bleibt der letzte inhaltsaendernde
	# Schritt, sonst zerbricht die Bundle-Versiegelung.
	/usr/bin/ditto "$NCPIN" "$app/Contents/Resources/ncpin"
	cp "$REPO/LICENSE" "$app/Contents/Resources/LICENSE"
	chmod 0755 "$app/Contents/Resources/ncpin"
	/usr/bin/python3 -B "$REPO/tools/localize_bundle.py" "$app" "$action"

	if [ -n "$SIGN_ID" ]; then
		codesign --force --options runtime --timestamp \
			--entitlements "$REPO/apps/ncpin.entitlements" --sign "$SIGN_ID" "$app"
		ncpin_message "   signiert (Developer ID): ${app:t}" "   signed (Developer ID): ${app:t}"
	else
		codesign --force --sign - "$app"
		ncpin_message "   lokal ad-hoc signiert: ${app:t}" "   signed locally (ad hoc): ${app:t}"
	fi
	codesign --verify --strict --deep "$app"
}

notarize_app() {
	local app="$1" name tmp zip
	name="${app:t}"
	tmp="$BUILD/notary-${name:r}"
	mkdir -p "$tmp"
	zip="$tmp/$name.zip"
	/usr/bin/ditto -c -k --keepParent "$app" "$zip"
	ncpin_message "   notarisiere $name …" "   notarizing $name …"
	xcrun notarytool submit "$zip" --keychain-profile "$NOTARY_PROFILE" --wait
	xcrun stapler staple "$app"
	xcrun stapler validate "$app"
	spctl --assess --type execute -vv "$app"
	ncpin_message "   notarisiert, gestapelt und von Gatekeeper akzeptiert: $name" \
		"   notarized, stapled and accepted by Gatekeeper: $name"
}

build_app local "Lokal halten" "$BUILT_APP1" "$BUNDLE_BASE.local"
build_app online "Speicher freigeben" "$BUILT_APP2" "$BUNDLE_BASE.online"

# Die Quick Actions rufen die CLI-Kopie in der INSTALLIERTEN App auf, nicht die
# im Repo. Ein .workflow-Bundle kann seinen eigenen Ort zur Laufzeit nicht
# ermitteln — Automator fuehrt nur ein Shell-Skript aus —, also braucht es einen
# absoluten Pfad. Der aus dem Repo waere der Pfad des Build-Macs: Repo
# verschoben oder geloescht, Quick Action tot (gefunden am 2026-08-04). Der Pfad
# in die App ist dagegen derselbe, den auch der Nutzer sieht, und ueberlebt
# jeden Umzug des Repos. Preis: Wer die App aus $APPS entfernt, verliert auch
# die Quick Action — das Skript sagt dann, woran es liegt.
/usr/bin/python3 "$REPO/quickactions/make_quickaction.py" \
	local "Lokal halten (Nextcloud)" "$APP1/Contents/Resources/ncpin" \
	"$BUILT_QA1" >/dev/null
/usr/bin/python3 "$REPO/quickactions/make_quickaction.py" \
	online "Speicher freigeben (Nextcloud)" "$APP2/Contents/Resources/ncpin" \
	"$BUILT_QA2" >/dev/null
/usr/bin/python3 -B "$REPO/tools/localize_bundle.py" "$BUILT_QA1" local
/usr/bin/python3 -B "$REPO/tools/localize_bundle.py" "$BUILT_QA2" online

if [ -n "$SIGN_ID" ] && [ "$NOTARIZE" = "1" ]; then
	notarize_app "$BUILT_APP1"
	notarize_app "$BUILT_APP2"
elif [ -n "$SIGN_ID" ]; then
	ncpin_message "   Notarisierung explizit uebersprungen (NCPIN_NOTARIZE=0)." \
		"   Notarization explicitly skipped (NCPIN_NOTARIZE=0)."
else
	ncpin_message "   Kein Developer-ID-Zertifikat: lokaler Ad-hoc-Build, kein Release." \
		"   No Developer ID certificate. This local ad hoc build is for testing only."
fi

# Vor dem ersten Zielschreibzugriff alle gebauten Besitzmarker erneut pruefen.
is_owned_tree "$BUILT_APP1" "$BUNDLE_BASE.local" || { ncpin_message "Besitzmarker fehlt: $BUILT_APP1" "Missing ownership marker: $BUILT_APP1" >&2; exit 1; }
is_owned_tree "$BUILT_APP2" "$BUNDLE_BASE.online" || { ncpin_message "Besitzmarker fehlt: $BUILT_APP2" "Missing ownership marker: $BUILT_APP2" >&2; exit 1; }
is_owned_tree "$BUILT_QA1" "$QA_BASE.local" || { ncpin_message "Besitzmarker fehlt: $BUILT_QA1" "Missing ownership marker: $BUILT_QA1" >&2; exit 1; }
is_owned_tree "$BUILT_QA2" "$QA_BASE.online" || { ncpin_message "Besitzmarker fehlt: $BUILT_QA2" "Missing ownership marker: $BUILT_QA2" >&2; exit 1; }

# Ausstieg fuer build.sh und release.sh: fertige Artefakte herausreichen, ohne
# irgendetwas zu installieren. Bewusst NACH den Besitzmarker-Pruefungen, damit
# auch der Staging-Weg nur geprueftes Material weitergibt.
if [ "$STAGE_ONLY" -eq 1 ]; then
	reject_if_protected "$STAGE_DIR" \
"FEHLER: --stage-only darf nicht nach $STAGE_DIR bauen.
Dort liegen ausschliesslich installierte, notarisierte Bundles." \
"ERROR: --stage-only cannot build in $STAGE_DIR.
Only installed, notarized bundles are allowed there."
	reject_stage_install_overlap
	/usr/bin/python3 -B "$REPO/tools/atomic_replace.py" --stage "$STAGE_DIR" "$PROTECTED_APPS" \
		"$APP1" "$APP2" "$QA1" "$QA2" "$LINK" -- \
		"$BUILT_APP1" "$BUILT_APP2" "$BUILT_QA1" "$BUILT_QA2"
	ncpin_message "BUILD OK: $STAGE_DIR (nicht installiert)" "BUILD OK: $STAGE_DIR (not installed)"
	exit 0
fi

# Zweite, harte Schranke unmittelbar vor dem Einsetzen. Der Vorabcheck oben
# prueft die Absicht (Zertifikat da, Notarisierung gewollt), diese Stelle das
# Ergebnis: Ohne angeheftetes Ticket am fertigen Bundle wird nach /Applications
# nichts installiert.
if target_needs_notary_ticket; then
	for artefakt in "$BUILT_APP1" "$BUILT_APP2"; do
		if ! xcrun stapler validate "$artefakt" >/dev/null 2>&1; then
			ncpin_message "FEHLER: kein angeheftetes Notary-Ticket: ${artefakt:t}" \
				"ERROR: no stapled notarization ticket: ${artefakt:t}" >&2
			ncpin_message "Installation nach $APPS abgebrochen; nichts veraendert." \
				"Installation in $APPS canceled. No changes were made." >&2
			exit 1
		fi
	done
fi

for ziel in "$SVC" "$LINKDIR"; do
	reject_if_protected "$ziel" \
"FEHLER: $ziel liegt in /Applications ($PROTECTED_APPS).
Dort liegen ausschliesslich notarisierte App-Bundles;
Quick Actions und der CLI-Symlink gehoeren woandershin." \
"ERROR: $ziel is inside /Applications ($PROTECTED_APPS).
Only notarized app bundles are allowed there. Choose another location for Quick Actions and the CLI symlink."
done

mkdir -p "$APPS" "$SVC" "$LINKDIR"

remove_stage() {
	local stage="$1"
	if path_exists "$stage"; then rm -rf -- "$stage"; fi
}

# Nach einem Swap liegt der herausgetauschte alte Stand am Stage-Pfad. Ist das
# ein FREMDES Artefakt, wurde das Ziel im Fenster zwischen Kollisionspruefung
# und Austausch ersetzt (die Kopie davor dauert). remove_stage wuerde es dann
# vernichten, obwohl ohne --force nichts Fremdes angefasst werden darf. Also
# zurücktauschen und abbrechen. Gibt immer 0 zurueck; der Aufrufer meldet den
# Fehlschlag.
#
# Nach dem Ruecktausch liegt am Stage-Pfad das, was gerade am Ziel lag — im
# Normalfall das eigene, frisch gebaute Artefakt. Wurde das Ziel im Fenster ein
# ZWEITES Mal fremd ersetzt, liegt dort aber ein weiteres fremdes Artefakt.
# Deshalb wird der Stage-Inhalt vor dem Loeschen geprueft und im Zweifel
# stehengelassen: Ungeprueften Stage-Inhalt nie loeschen.
rollback_foreign_swapout() {  # $1=stage $2=ziel $3=besitzer (leer = CLI-Symlink)
	local stage="$1" destination="$2" owner="${3:-}" stage_is_own=0
	if /usr/bin/python3 "$REPO/tools/atomic_replace.py" "$destination" "$stage"; then
		if [ -n "$owner" ]; then
			if is_owned_tree "$stage" "$owner"; then stage_is_own=1; fi
		else
			if is_owned_link "$stage"; then stage_is_own=1; fi
		fi
		ncpin_message "Kollision: $destination wurde waehrend der Installation ersetzt." \
			"Conflict: $destination was replaced during installation." >&2
		if [ "$stage_is_own" -eq 1 ]; then
			remove_stage "$stage"
			ncpin_message "Das fremde Artefakt wurde zurueckgelegt; dieser Schritt wurde nicht installiert." \
				"Restored the unrelated item and skipped this installation step." >&2
		else
			ncpin_message "Das Ziel wurde erneut fremd ersetzt; nicht geloescht: $stage" \
				"The target was replaced again. Preserved at $stage" >&2
		fi
	else
		ncpin_message "FEHLER: Ruecktausch fehlgeschlagen — fremdes Artefakt liegt unter $stage." \
			"ERROR: could not undo the swap. The unrelated item is at $stage." >&2
	fi
}

install_stage() {
	local stage="$1" destination="$2" owner="${3:-}" new_id old_id stage_id destination_id swap_result=0
	TX_SWAPPING=1
	new_id="$(artifact_identity "$stage")"
	old_id="$(artifact_identity "$destination")"
	if [ -z "$new_id" ]; then
		ncpin_message "FEHLER: Stage-Identitaet fehlt; nicht geloescht: $stage" \
			"ERROR: missing staging identity. Preserved at $stage" >&2
		end_swap
		return 1
	fi
	/usr/bin/python3 "$REPO/tools/atomic_replace.py" "$stage" "$destination" || swap_result=$?
	stage_id="$(artifact_identity "$stage")"
	destination_id="$(artifact_identity "$destination")"
	# Ein Signal kann den Helfer nach dem Rename treffen. Deshalb den realen
	# Zustand abgleichen, bevor irgendein Stage-Inhalt geloescht wird.
	if [ "$destination_id" = "$new_id" ] && [ "$stage_id" != "$new_id" ]; then
		if [ "$swap_result" -eq 0 ] && [ "$FORCE" -eq 0 ] && [ -n "$stage_id" ]; then
			if { [ -n "$owner" ] && ! is_owned_tree "$stage" "$owner"; } \
					|| { [ -z "$owner" ] && ! is_owned_link "$stage"; }; then
				rollback_foreign_swapout "$stage" "$destination" "$owner"
				end_swap
				return 1
			fi
		fi
		remember_swap "$destination" "$stage" "$new_id" "$stage_id"
	else
		if [ "$stage_id" = "$new_id" ]; then
			remove_stage "$stage"
		else
			ncpin_message "FEHLER: Austauschzustand unklar; Stage erhalten: $stage" \
				"ERROR: unknown swap state. Staged item preserved at $stage" >&2
		fi
		if [ "$destination_id" != "$old_id" ]; then
			ncpin_message "FEHLER: Ziel waehrend des Austauschs veraendert: $destination" \
				"ERROR: target changed during the swap: $destination" >&2
		fi
		swap_result=1
	fi
	end_swap
	return "$swap_result"
}

install_tree() {
	local source="$1" destination="$2" owner="$3" parent stage
	# Der Build kann dauern. Deshalb unmittelbar vor jedem Austausch erneut
	# pruefen, ob seit dem Preflight ein fremdes Ziel aufgetaucht ist.
	assert_replaceable_tree "$destination" "$owner"
	parent="$(dirname "$destination")"
	stage="$(mktemp -d "$parent/.ncpin-stage.XXXXXX")"
	if ! /usr/bin/ditto "$source" "$stage"; then
		remove_stage "$stage"
		return 1
	fi
	install_stage "$stage" "$destination" "$owner"
}

install_link() {
	local destination="$1" parent stage
	assert_replaceable_link "$destination"
	parent="$(dirname "$destination")"
	stage="$parent/.ncpin-stage-link-$$-$RANDOM"
	if path_exists "$stage"; then
		ncpin_message "FEHLER: Stage-Pfad existiert bereits: $stage" "ERROR: staging path already exists: $stage" >&2
		return 1
	fi
	ln -s "$NCPIN" "$stage"
	install_stage "$stage" "$destination"
}

install_tree "$BUILT_APP1" "$APP1" "$BUNDLE_BASE.local"
install_tree "$BUILT_APP2" "$APP2" "$BUNDLE_BASE.online"
install_tree "$BUILT_QA1" "$QA1" "$QA_BASE.local"
install_tree "$BUILT_QA2" "$QA2" "$QA_BASE.online"
install_link "$LINK"

ncpin_message "1) CLI verlinkt: $LINK -> $NCPIN" "1) CLI linked: $LINK -> $NCPIN"
ncpin_message "2) Apps installiert: $APP1" "2) Apps installed: $APP1"
echo "                    $APP2"
ncpin_message "3) Quick Actions installiert: $QA1" "3) Quick Actions installed: $QA1"
echo "                             $QA2"

if [ "${NCPIN_SKIP_REGISTRATION:-0}" != "1" ]; then
	LSREG="/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister"
	[ -x "$LSREG" ] && "$LSREG" -f "$APP1" "$APP2" 2>/dev/null
	/System/Library/CoreServices/pbs -update 2>/dev/null || true
	killall Dock 2>/dev/null || true
fi

TX_COMMITTED=1

case ":$PATH:" in
	*":$LINKDIR:"*) ;;
	*) ncpin_message "Hinweis: $LINKDIR ist nicht in PATH." "Note: $LINKDIR is not in PATH." ;;
esac

echo
echo "Test: ncpin doctor"
