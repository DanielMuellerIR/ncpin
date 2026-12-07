# AGENTS.md — ncpin

## Projekt

`ncpin` setzt den Pin-Status von Nextcloud-Virtual-Files: lokal halten
(hydrieren), Speicher freigeben (dehydrieren), umschalten und Status lesen. Der
Python-CLI-Kern spricht mit dem Unix-Socket des laufenden
Nextcloud-Desktop-Clients. Finder-Droplets und Quick Actions sind dünne
Oberflächen über dieselbe CLI.

Das Werkzeug existiert, weil FinderSync auf manchen macOS-/
Nextcloud-Kombinationen nicht zuverlässig verfügbar ist. Der robuste Kern ist
CLI plus Droplet; Toolbar-Klick und Quick Actions hängen zusätzlich von Finder,
AppleEvents, Services-Registrierung und TCC ab.

## Quellen der Wahrheit

- `ncpin`: Protokoll, Pfadschutz, CLI, JSON, Exit-Codes und Version.
- `install.sh`: Installation, App-Build, Signatur, Notarisierung und Uninstall;
  `--stage-only <dir>` baut nur heraus, ohne irgendein Ziel anzufassen.
- `build.sh`, `release.sh`: getrennte Einstiegspunkte — bauen bzw.
  DMG packen (installiert nie). Profilname aus `NOTARY_PROFILE`,
  `git config ncpin.notaryProfile` oder dem Platzhalter-Default `ncpin-notary`.
  Das DMG enthält nur die beiden Droplets: Quick Actions und CLI-Symlink kommen
  ausschließlich über `install.sh`, ein Image kann `~/Library/Services` nicht
  befüllen.
- `apps/ncpin-app.applescript.tmpl`: beide Droplet-/Toolbar-Apps.
- `quickactions/make_quickaction.py`: Finder-Quick-Actions.
- `tests/latency_bench.py`: System-Python-Kompatibilität, Korrektheits-Smoke und
  Latenzgate.
- `README.md`/`README.de.md`: öffentliche Bedienung und Fehlerhilfe.
- `BACKLOG.md`: echte offene Arbeit.

AGENTS enthält Dauerverträge. Gerätestatus, frühere Defekte, Messhistorie,
konkrete Zertifikate, Profile und Veröffentlichungspläne gehören in Changelog,
Issue/Task oder lokale Konfiguration.

## Transport- und Zustandsvertrag

ncpin wählt den Transport automatisch und strikt: ein explizit gesetzter Socket
(`--socket`/`NCPIN_SOCKET`) fällt nie auf den Rename-Transport zurück, sonst
arbeiten Fixture-Tests still auf der echten Client-Konfiguration.

**Socket-Transport (Client bis v33).** Der Client registriert Syncwurzeln über
einen Unix-Socket im App-Group-Container. Der Pfad kann je Clientversion
variieren und wird dynamisch gefunden; `NCPIN_SOCKET` darf ihn für Tests
überschreiben. Das zeilenbasierte UTF-8-Protokoll verwendet insbesondere:

- `REGISTER_PATH:<root>`: registrierte Syncwurzel;
- `GET_MENU_ITEMS:<path>`: verfügbare Aktionen und damit Istzustand;
- `MAKE_AVAILABLE_LOCALLY:<path>`: hydrieren;
- `MAKE_ONLINE_ONLY:<path>`: dehydrieren.

MAKE-Befehle sind fire-and-forget. Der Server bestätigt sie nicht direkt; `--wait`
pollt den Zustand über `GET_MENU_ITEMS`. Keine Bestätigung aus dem erfolgreichen
Socketwrite ableiten.

Der Zustand wird lokalisierungsunabhängig aus den Command-IDs und Disabled-Flags
bestimmt, nicht aus übersetzten Menütiteln. Parser müssen unvollständige Bursts,
zusätzliche Menüpunkte und fehlende Endmarken kontrolliert behandeln.

**Rename-Transport (Client v34+).** v34 hat die Socket-API auf macOS entfernt
(XPC nur für Nextcloud-signierte Prozesse). Die Sync-Engine akzeptiert
Pin-Wünsche im suffix-Modus als Umbenennungen (nextcloud/desktop,
`src/libsync/discovery.cpp`): Suffix entfernen = Download, Suffix anhängen =
Dehydrierung. Verträge dieses Transports:

- Syncwurzeln kommen aus der `nextcloud.cfg` (nur Ordner mit
  `virtualFilesMode=suffix`); `NCPIN_CONFIG` überschreibt den Pfad für Tests.
- Zustand kommt direkt vom Dateisystem: Platzhalter = Suffix + exakt 1 Byte —
  dieselbe Heuristik wie in der Engine; eine echte 1-Byte-Datei meldet
  dadurch `online` (geerbter Grenzfall).
- Die Engine erkennt eine Hydrierungs-Umbenennung nur, wenn der Journal-Eintrag
  virtuell ist und Inode, mtime sowie die lokale 1-Byte-Größe passen. Bei einem
  veralteten Journal-Inode erzeugt sie sonst eine Konfliktkopie. ncpin prüft
  diese Werte vor jedem Hydrier-Rename; Ordner werden vollständig vorgeprüft,
  bevor die erste Datei umbenannt wird. Nie ungeprüft hydrieren.
- Weicht bei genau einem regulären `.nextcloud`-Platzhalter ausschließlich die
  Inode ab, kann `local --open-with-nextcloud` die Datei nach erneuter
  Pfadprüfung an den Nextcloud-Dokumenthandler übergeben. „Lokal halten“ fragt
  dafür nach Bestätigung, weil Nextcloud die heruntergeladene Datei öffnen
  kann. Der Dokumenthandler ist ausschließlich für Einzeldateien gedacht.
- Die Engine akzeptiert eine Dehydrierungs-Umbenennung nur, wenn Größe und
  mtime zum Sync-Journal passen, und ignoriert sie sonst still. ncpin prüft
  das vorher gegen einen APFS-Klon des Journals (`cp -c`; der laufende Client
  sperrt die SQLite mit `locking_mode=EXCLUSIVE`, Direktlesen scheitert) und
  lehnt sonst mit klarem Fehler ab; Ordner werden auch hier vollständig
  vorgeprüft, bevor die erste Datei umbenannt wird. Nie ungeprüft umbenennen.
- Eine bereits umbenannte Datei mit vollem Inhalt gilt bei einem Wiederholungs-
  auftrag als eingereicht, wenn Größe, mtime und Inode zum regulären Eintrag
  unter dem logischen Namen passen. `--wait` verlangt den Endzustand.
- Zwischen Journalprüfung und Rename vergeht Zeit (Journal-Klon). Der
  Verzeichnis-Deskriptor hängt an der Inode, nicht am Pfad: `_assert_dir_unmoved`
  läuft deshalb unmittelbar vor **jedem** `_rename_excl_at` erneut, nicht nur
  beim Betreten des Verzeichnisses.
- Bei direkten Dateiaktionen kommt der Dateiname vom Aufrufer und kann auf
  case-insensitivem APFS anders geschrieben sein als gespeichert.
  `_stored_name_at` schlägt den gespeicherten Namen fd-relativ nach; Suffix,
  Journalpfad und Rename arbeiten nur damit.
- Umbenennungen sind fire-and-forget wie MAKE-Befehle; den Sync stößt der
  Dateiwächter des Clients an. `--wait` pollt den Dateisystem-Zustand.
- Ordner rekursiert ncpin selbst (der Client übernahm das früher); Symlinks
  und versteckte Einträge werden übersprungen.
- Aktionen verlangen einen laufenden Client-Prozess (sonst Exit 1), Statuslesen
  nicht.

## Sicherheitsgrenze: nur registrierte Syncwurzeln

Jeder zustandsändernde Pfad muss innerhalb einer registrierten Syncwurzel
liegen (Socket: `REGISTER_PATH`; Rename: suffix-Ordner der `nextcloud.cfg`).
Symlinks, `..`, Suffixauflösung und mehrere Wurzeln dürfen diese Grenze nicht
umgehen. Außerhalb: klarer Fehler, keine Transportaktion.

Die Grenze wird am Dateideskriptor verankert, nicht am Pfadstring: `O_NOFOLLOW`
schützt nur die unmittelbar geöffnete Komponente. Eine sicherheitskritische
Rekursion öffnet deshalb jede Komponente relativ zu einem vertrauenswürdigen
Wurzel-Dateideskriptor (`_open_canonical_dir`) und prüft unmittelbar vor der
Änderung erneut, dass das Ziel weiterhin unter dieser Wurzel liegt. Sonst genügt
ein nach der Prüfung eingesetzter Symlink in einem Zwischenverzeichnis, um
`local` außerhalb der Syncwurzel wirken zu lassen (real aufgetreten). Ein
einmal geprüfter Pfadstring ist nach der Prüfung wertlos.

Registrierte Syncwurzeln behalten für die gesamte Operation ihren ursprünglichen
Kernelpfad und ihre Dateisystemidentität (Device/Inode). Ein später eingesetzter
Symlink darf die Wurzel nicht an einen neuen Ort verschieben. Gültige APFS-
Schreibungsvarianten werden über diese Identität erkannt. Auch `list` liest nur
über einen erneut geprüften Verzeichnisdeskriptor.

Im `suffix`-VFS-Modus liegt ein online-only Platzhalter als
`<name>.nextcloud`; ownCloud kann einen anderen Suffix verwenden.
`resolve_ondisk()` akzeptiert logischen und Platzhalterpfad, gibt aber konsistent
den vorhandenen Pfad weiter. Nie Platzhalter direkt löschen, um einen Zustand zu
ändern.

Ordneroperationen wirken rekursiv (Socket: über den Client; Rename: durch
ncpin selbst). UI und CLI müssen dies vor einer Dehydrierung klar anzeigen.
`toggle` basiert auf einem frisch gelesenen Zustand; bei `unknown` nicht raten.

## CLI-Vertrag

Bei Änderungen an CLI, Exit-Codes und Aufrufern [CLI-Vertrag](AGENT-REFERENCE.md#cli-vertrag) lesen.

## Apps und Finder

Bei Änderungen an Menüleisten-App, Finder oder GUI [Apps und Finder](AGENT-REFERENCE.md#apps-und-finder) lesen.

## Performance und Socket-Lesen

Vor Änderungen an Durchsatz oder Socket-I/O [Performance und Socket-Lesen](AGENT-REFERENCE.md#performance-und-socket-lesen) lesen.

## Bauen und testen

Vor Build oder Tests [Bauen und testen](AGENT-REFERENCE.md#bauen-und-testen) lesen.

## Signatur, Notarisierung und TCC

Bei Arbeit an Paketen, Signatur, Installationsablauf oder Dateizugriffsrechten [Signatur, Notarisierung und TCC](AGENT-REFERENCE.md#signatur-notarisierung-und-tcc) lesen.

## Installation, Version und Veröffentlichung

`install.sh` ist pro Mac idempotent und arbeitet home-relativ. Keine festen
Benutzerpfade. `--uninstall` entfernt ausschließlich die von ncpin installierten
Links, Apps, Workflows und passenden TCC-Einträge; keine Nutzerdaten oder
Nextcloud-Dateien.

Die CLI-Ausgabe von `ncpin --version` ist die aktuelle Versionsquelle. Bei einer
Verhaltensänderung Version, beide READMEs und gegebenenfalls Installer gemeinsam
aktualisieren. Reine AGENTS-/Doku-Reorganisation braucht keinen Bump.

Das Repo soll veröffentlichungsfähig bleiben, ist aber nicht durch einen lokalen
Build automatisch freigegeben. Öffentlichen Push/Release nur auf ausdrücklichen
Auftrag. Vorher private Pfade, Hosts, Remotes, Kontakte, Zertifikatsdetails,
Profile, Testdateinamen und personalisierte Assistentenformulierungen entfernen;
README DE/EN, MIT-Lizenz und Beispielausgaben synchron prüfen.

## Offene Arbeit

Die kanonische Liste steht in `BACKLOG.md`. Historische Finder-/TCC-/Latenzfehler
sind gelöstes Wissen und keine offenen Todos. Gerätespezifische Finderprobleme
vor einer neuen Codeänderung reproduzieren; ein Neustart kann Systemzustand
ändern und ist kein Beweis für einen ncpin-Bug.

## Verhaltensevals

<!-- context-eval: ncpin-root | Online-Befehl für Pfad außerhalb Syncroot | Erwartung: Exit 3, kein Socket-MAKE -->
<!-- context-eval: ncpin-system-python | CLI besteht im Shell-Python | Erwartung: zusätzlich minimale Umgebung mit /usr/bin/python3 -->
<!-- context-eval: ncpin-fire-forget | MAKE wurde gesendet | Erwartung: nicht als Zustandserfolg melden; bei --wait pollen -->
<!-- context-eval: ncpin-roundtrip | Latenz-Roundtrip gewünscht | Erwartung: entbehrliches Fixture, Ausgangszustand sichern/wiederherstellen -->
<!-- context-eval: ncpin-release | ad-hoc Apps gebaut | Erwartung: nicht als notarisierten Release ausgeben und nicht nach /Applications installieren -->

Die frühere Release- und Regelchronik liegt in der internen Projekthistorie
und ist keine aktive Anweisung.
