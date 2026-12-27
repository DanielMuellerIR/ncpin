**🌐 Sprache / Language:** [English](README.md) · [Deutsch](README.de.md)

# ncpin

Mit ncpin lassen sich Dateien und Ordner aus Nextcloud unter macOS
**lokal halten** oder auf **nur online** umstellen. Nextcloud lädt Dateien
daraufhin herunter oder ersetzt lokale Kopien durch kleine Platzhalter.

ncpin bietet dieselben Aktionen über die Kommandozeile und zwei Apps an,
auf die sich Dateien ziehen lassen. Das hilft auch, wenn die Nextcloud-
Erweiterung im Finder kein Menü anzeigt.

Voraussetzung ist ein Nextcloud-Sync-Ordner mit virtuellen Dateien im
`suffix`-Modus. Bis Client v33 verwendet ncpin den lokalen Unix-Socket.
Seit Client v34 nimmt Nextcloud Pin-Wünsche über das Umbenennen von
`.nextcloud`-Dateien entgegen. ncpin wählt den verfügbaren Weg automatisch.
`./ncpin doctor` zeigt im ausgecheckten Projekt den erkannten Transport.
[Technische Einzelheiten](#wie-es-funktioniert)

## Installation

Öffne das notarisierte DMG und ziehe die beiden Apps nach „Programme“.
Mit `./ncpin` kannst du die CLI direkt aus dem Checkout aufrufen. Der Installer
richtet zusätzlich die Verknüpfung für die Kommandozeile und die Finder-
Schnellaktionen ein.

```sh
./install.sh   # im ausgecheckten Projekt
```

Der Installer ist idempotent und pro-Mac:

1. verlinkt die CLI `ncpin` aus diesem Checkout in eines der üblichen
   Binärverzeichnisse,
2. baut zwei Apps nach `/Applications` (`Lokal halten`, `Speicher freigeben`) — dieses Ziel verlangt einen notarisierten Build, siehe unten,
3. installiert zwei Finder-Schnellaktionen (Rechtsklick → Schnellaktionen).

Das Checkout am selben Ort lassen, solange der CLI-Link verwendet wird.
Liegt sein Zielordner außerhalb von `PATH`, meldet das der Installer.

Apps und Workflows werden zunächst vollständig in einem temporären Verzeichnis gebaut und geprüft
und erst danach atomar eingesetzt. Gleichnamige fremde Apps, Workflows oder CLI-Ziele werden nicht
überschrieben. Eine bewusste Übernahme ist mit `./install.sh --force` möglich.
Seit ncpin 1.3.6 bleiben alle fünf Altstände bis zum Abschluss der Installation und App-Registrierung
erhalten. Bei einem späteren Fehler werden sie in umgekehrter Reihenfolge wiederhergestellt;
bei einer fehlgeschlagenen Erstinstallation werden die neuen Artefakte entfernt. Ersetzt ein anderer
Prozess während des Rollbacks ein Ziel, erhält der Installer die Sicherung und meldet ihren Pfad,
statt das veränderte Ziel zu überschreiben.
Der Aufruf `./install.sh --uninstall` entfernt ausschließlich Artefakte mit passendem ncpin-Besitzmarker
beziehungsweise den exakten ncpin-Symlink.

Der Installer installiert seit 1.4.0 zweisprachige Apps und Schnellaktionen.
Steht Deutsch in den macOS-Spracheinstellungen an erster Stelle, verwendet
ncpin Deutsch. Andernfalls verwendet es Englisch. Die Namen auf dem Datenträger
bleiben `Lokal halten` und `Speicher freigeben`. Finder kann je nach verfügbaren
Lokalisierungen einen Namen aus einer weiteren bevorzugten Sprache anzeigen.
Installiere erneut, um vorhandene Apps und Schnellaktionen zu aktualisieren.

Befehle, Optionen, JSON-Schlüssel, Zustandswerte und Fehlercodes sind in beiden
Sprachen gleich. Das JSON-Feld `error` enthält eine übersetzte Meldung. Skripte
können den Exit-Code und, falls vorhanden, `error_code` auswerten.
[Änderungen](CHANGELOG.de.md)

### Signierung, Notarisierung und Berechtigungen

Liegt ein **Developer-ID**-Zertifikat im Schlüsselbund, signiert `install.sh` die zwei Apps
automatisch (Developer ID + Hardened Runtime), **notarisiert und stapelt** sie und prüft sie danach
mit Gatekeeper. Jeder Signatur-, Notary-, Staple- oder Gatekeeper-Fehler bricht die Installation ab;
der vorher installierte Stand bleibt erhalten. Ohne Zertifikat fällt der Installer auf lokale
Ad-hoc-Signierung zurück; ein solcher Build läuft lokal (beim ersten Start ggf. einmal Rechtsklick
→ Öffnen), wird aber **nie** nach `/Applications` installiert: Dort liegen ausschließlich Bundles
mit angeheftetem Notary-Ticket. Der Installer bricht mit Exit-Code 2 ab, noch bevor er etwas baut;
für `NCPIN_NOTARIZE=0` gilt dasselbe. Auch ein reiner Build (`./build.sh <ziel>` beziehungsweise
`./install.sh --stage-only <ziel>`) verweigert `/Applications` mit Exit-Code 2 — dieser Weg prüft
kein Notary-Ticket. Staging lehnt außerdem Überlappungen mit konfigurierten Installationszielen ab,
einschließlich Alias-Pfaden. Stattdessen:

```sh
./build.sh                            # Apps bleiben im Projektordner build/
NCPIN_APPS_DIR="$HOME/Applications" ./install.sh  # anderes Ziel für die Apps wählen
```

Die Skripte für einen reinen Build oder ein DMG lassen die installierten
Apps unberührt.

```sh
./build.sh ./build-test           # nur bauen, mit eigenem Zielordner
./release.sh                      # signiertes und notarisiertes build/dmg/ncpin.dmg
./release.sh --no-finder-layout   # ohne Finder-Fensterlayout (headless)
```

> Das DMG enthält die beiden Apps und eine zweisprachige `README.txt`.
> `./install.sh` richtet die CLI-Verknüpfung und die Finder-Schnellaktionen
> unter `~/Library/Services` ein.

Jede App trägt eine eigene Kopie der CLI `ncpin` im Bundle
(`Contents/Resources/ncpin`) und löst sie zur Laufzeit bundle-relativ auf. In einem Droplet steht
damit kein absoluter Pfad des Build-Macs; die Apps funktionieren auch, wenn man sie aus dem DMG auf
einen anderen Mac zieht oder später verschiebt. Für eine neue CLI im App-Bundle die Apps erneut über `./install.sh`
installieren oder durch neu gebaute Apps aus dem DMG ersetzen. Finder-
Schnellaktionen verwenden die CLI der App am ursprünglichen Installationspfad.

Die Apps prüfen und übergeben den Auftrag und bestätigen anschließend die Übergabe. Nextcloud führt Downloads oder Speicherfreigaben im Hintergrund zu Ende. Wer ausdrücklich auf den Zielzustand warten möchte, nutzt die CLI mit `--wait`.

Bei einem veralteten Sync-Journaleintrag für eine einzelne `.nextcloud`-Datei bietet „Lokal halten“ die Schaltfläche **Mit Nextcloud laden** an. Nach der Bestätigung lädt der Client die Datei und kann sie anschließend in der Standard-App öffnen. Für ganze Ordner steht die Verfügbarkeitsaktion im Ordnermenü der Nextcloud-Einstellungen zur Verfügung.

- Der Installer sucht die Developer ID automatisch oder verwendet `NCPIN_SIGN_ID`.
  Ein leerer Wert erzwingt Ad-hoc-Signierung. `NCPIN_NOTARIZE=0` schaltet die
  Notarisierung aus. Für den Profilnamen verwendet der Installer zuerst
  `NCPIN_NOTARY_PROFILE`, dann `NOTARY_PROFILE` und danach die lokale
  Git-Einstellung `ncpin.notaryProfile`. Für einen Release `NOTARY_PROFILE`
  oder die Git-Einstellung verwenden.
- Beim Klick auf die App in der Finder-Symbolleiste liest sie die aktuelle
  Auswahl per Apple Events. Beim ersten Mal fragt macOS
  *„… möchte den Finder steuern"* → **Erlauben** (Systemeinstellungen → Datenschutz & Sicherheit →
  Automatisierung). Die Apps tragen das Entitlement `com.apple.security.automation.apple-events`,
  damit der Hardened Runtime das zulässt; ohne dieses blockt macOS das Event noch vor dem Prompt
  (Fehler `-1743`).

## Nutzung über die Kommandozeile

```sh
ncpin local  ~/Nextcloud/Film.mp4       # lokal holen (hydrieren)
ncpin online ~/Nextcloud/Film.mp4       # Speicher freigeben (dehydrieren)
ncpin toggle ~/Nextcloud/Ordner         # umschalten (Ordner = rekursiv)
ncpin status ~/Nextcloud/Film.mp4       # aktuellen Zustand zeigen
ncpin doctor                            # Client/Transport/Sync-Ordner prüfen

ncpin local --wait ~/Nextcloud/Film.mp4 # blockiert, bis Zustand erreicht
ncpin local --open-with-nextcloud ~/Nextcloud/Film.mp4 # erlaubt direktes Laden und Öffnen
ncpin status --json ~/Nextcloud/*.pdf   # JSON-Array mit einem Ergebnis je Pfad
```

`local`, `online` und `toggle` verlangen mindestens einen Pfad und erlauben `--wait`/`--timeout`;
`status` verlangt mindestens einen Pfad, `list` genau einen und `doctor` keinen. Falsche Arity oder
Optionen enden mit Exit 2, bevor irgendein Transport angefasst wird. Optionen dürfen auch zwischen
mehreren Pfaden stehen (macOS-System-Python eingeschlossen).

Ordneraktionen wirken rekursiv. Beim Rename-Transport überspringt ncpin
symbolische Links und versteckte Einträge. Vor dem Freigeben von Ordnerinhalten zeigt die CLI einen Rekursionshinweis (außer mit `--json` oder `--quiet`); Apps und Quick Actions verlangen eine Bestätigung, bevor sie den ersten gewählten Eintrag ändern. `list` lässt Namen mit Zeilenumbrüchen aus, damit daraus keine getrennten Picker-Einträge entstehen. Ein unlesbarer Ordner liefert Exit 1.

Der Datei-Suffix wird automatisch aufgelöst: egal ob du `Film.mp4` oder den Platzhalter
`Film.mp4.nextcloud` angibst.

### Exit-Codes

| Code | Bedeutung |
|------|-----------|
| 0 | ok |
| 1 | Laufzeitfehler (Client läuft nicht / kein Transport / noch nicht gesynct / `--wait`-Timeout) |
| 2 | Aufruf-Fehler (falsche Argumente) |
| 3 | ein/mehrere Pfade nicht gefunden oder nicht in einem Nextcloud-Ordner |

### JSON-Beispiel

```sh
$ ncpin status --json ~/Nextcloud/Beispiele/Nextcloud\ intro.mp4
[
  {
    "path": "/Users/.../Nextcloud/Beispiele/Nextcloud intro.mp4.nextcloud",
    "op": "status",
    "state": "online"
  }
]
```

`state` ist `local`, `online` oder `unknown`.

### Konfiguration über Umgebungsvariablen

- `NCPIN_SUFFIX` — Platzhalter-Suffix (Standard `.nextcloud`; ownCloud: `.owncloud`)
- `NCPIN_SOCKET` — Socket-Pfad strikt vorgeben. Ein stale Override erzeugt einen Fehler und fällt
  weder auf einen anderen Socket **noch auf den Rename-Transport** zurück. Die automatische Suche
  akzeptiert nur Unix-Sockets, die mit mindestens einem `REGISTER_PATH` antworten.
- `NCPIN_CONFIG` — Pfad der Client-Konfiguration (`nextcloud.cfg`) strikt vorgeben, aus der der
  Rename-Transport seine Syncwurzeln liest (vor allem für Tests).

## Nutzung im Finder

Zum Ziehen auf die Apps sind weder Finder-Erweiterung noch Finder-
Automationsberechtigung erforderlich.

- Die zwei Apps aus `/Applications` ins **Dock** legen. Datei(en) im Finder auswählen und auf das
  Dock-Icon **ziehen** → hydrieren / Speicher freigeben. Braucht weder Finder-Erweiterungen noch
  AppleEvents.
- Alternativ Dateien direkt auf die App ziehen (Dock, Finder, oder die App als Drop-Ziel in der
  Finder-Toolbar).

„Lokal halten“ fragt vor der Übergabe einer Datei mit veraltetem Platzhalter
an Nextcloud nach. „Speicher freigeben“ fragt nach, bevor es ganze Ordner
auf „nur online“ umstellt.

### Schnellaktionen und Symbolleiste

- **Rechtsklick → Schnellaktionen → „Lokal halten (Nextcloud)" / „Speicher freigeben (Nextcloud)"**.
- **Toolbar-Klick:** App mit ⌘ in die Finder-Toolbar ziehen, dann in einem Nextcloud-Ordner
  anklicken. Ist etwas markiert, wirkt der Klick auf die Auswahl; sonst öffnet sich ein
  **Auswahlmenü** mit dem Ordnerinhalt (Mehrfachauswahl, OK/Abbrechen, Esc bricht ab) — ohne
  Drag&Drop, also ohne Risiko, beim Verfehlen des Icons versehentlich einen Ordner zu verschieben.
  (Braucht funktionierende Finder-AppleEvents.)

> **Bekannte Einschränkung (macOS 26.x auf manchen Macs):** Das Finder-Erweiterungs-/Services-
> System kann defekt sein — dann erscheinen die Schnellaktionen nicht, und Finder-AppleEvents
> laufen in Timeout (`-1712`), wodurch der Toolbar-**Klick** nicht funktioniert (die App bricht
> dann nach 5 s mit passendem Hinweis ab statt zu hängen). Eine verweigerte Automation-Berechtigung
> (`-1743`) wird davon unterschieden; nur eine wirklich leere Auswahl öffnet den Ordner-Picker.
> In beiden Fehlerfällen nennt die App **Droplet** und **CLI** als Ausweichweg und schreibt keine
> ausgewählten Pfade in ein dauerhaftes Debuglog.
> Symptome desselben Defekts: FinderSync-Extension lässt sich nicht aktivieren, fremde
> Quick Actions (z.B. PeaZip) verschwinden zeitweise. Ein **Neustart** kann das Subsystem wieder
> beleben; ein reiner `killall Finder` reicht oft nicht.

Tauchen die Schnellaktionen (bei gesundem Finder) nicht auf: Systemeinstellungen → Anmeldeobjekte &
Erweiterungen → Erweiterungen → Finder → Häkchen prüfen, danach `killall Finder`.

## Wie es funktioniert

### Socket-Transport (Client bis v33)

Der Client hört auf einem Unix-Socket im App-Group-Container:

```
~/Library/Group Containers/<TeamID>.com.nextcloud.desktopclient/s
```

Protokoll (zeilenbasiert, UTF-8, je Zeile mit `\n`):

```
REGISTER_PATH:/Users/.../Nextcloud         # schickt der Server beim Verbinden
GET_MENU_ITEMS:<pfad>                       # liefert u.a. den Ist-Pin-Zustand
MAKE_AVAILABLE_LOCALLY:<pfad>               # hydrieren / pin „immer lokal"
MAKE_ONLINE_ONLY:<pfad>                     # dehydrieren / Speicher freigeben
```

Den Ist-Zustand liest ncpin lokalisierungs-unabhängig daran ab, welche Menü-Aktion gerade
aktiv (nicht ausgegraut) ist.

### Rename-Transport (Client v34+)

Client v34 hat die Socket-API auf macOS entfernt; der XPC-Ersatz akzeptiert nur Nextclouds eigene
signierte Prozesse. ncpin steuert die Sync-Engine deshalb über die Mechanik, die sie für den
suffix-Modus eingebaut hat ([discovery.cpp](https://github.com/nextcloud/desktop/blob/stable-34.0/src/libsync/discovery.cpp)):

- **hydrieren:** `datei.pdf.nextcloud` → `datei.pdf` umbenennen. Vorher verlangt ncpin einen
  virtuellen Journal-Eintrag, dessen Inode und mtime zum 1-Byte-Platzhalter passen. Bei einem
  veralteten Inode würde der Client statt des Downloadwunsches eine Konfliktkopie erkennen; ncpin
  lehnt die Umbenennung deshalb ab. Für genau eine Datei erlaubt `local --open-with-nextcloud`
  in diesem Fall die Übergabe an den Nextcloud-Dokumenthandler. Dieser kann die Datei nach dem
  Download öffnen;
- **dehydrieren:** `datei.pdf` → `datei.pdf.nextcloud` umbenennen — der Client ersetzt den Inhalt
  durch einen 1-Byte-Platzhalter. Die Engine akzeptiert das nur, wenn Größe und mtime noch zum
  Sync-Journal passen. Da der laufende Client das Journal sperrt, prüft ncpin
  eine temporäre Kopie, nach Möglichkeit einen APFS-Klon. Weichen die Werte ab,
  lehnt ncpin den Auftrag vor der Umbenennung ab. Eine Suffixdatei mit vollem Inhalt gilt bei einem
  erneuten Freigabeauftrag als bereits beauftragt, wenn Inode, Größe und Änderungszeit mit der
  regulären Datei im Journal übereinstimmen. `--wait` wartet weiter auf den 1-Byte-Platzhalter;
- **Zustand:** direkt aus dem Dateisystem — ein Platzhalter ist `<name>.nextcloud` mit exakt
  1 Byte (dieselbe Heuristik verwendet die Engine selbst);
- **Syncwurzeln:** aus der `nextcloud.cfg` des Clients (Ordner mit `virtualFilesMode=suffix`);
  es gelten dieselben Pfadgrenzen-Prüfungen wie beim Socket-Transport;
- **Ordner:** rekursiert ncpin selbst. Vor einer Hydrierung wie vor einer Dehydrierung prüft es
  den gesamten Baum, bevor es die erste Datei umbenennt; ein veralteter Journal-Eintrag oder eine
  noch nicht gesyncte Datei hinterlässt damit keinen absichtlich halb umgestellten Ordner.

Eine echte 1-Byte-Datei mit dem Platzhalter-Suffix meldet ncpin als `online`,
weil sie dieselben Merkmale wie ein Platzhalter hat.

## Tests / Latenz-Benchmark

`tests/latency_bench.py` misst den **Overhead** pro Aufruf (Verbinden + Handshake + eine
Zustands-Abfrage, ohne Netzwerk) und dient als Regressions-Gate — damit künftige Änderungen die
Drop→fertig-Latenz nicht heimlich wieder hochziehen. Gemessen wird gegen denselben Interpreter,
den die Droplet-Apps nutzen (macOS-System-Python `/usr/bin/python3`), nicht gegen das Python der
Login-Shell.

```bash
python3 tests/latency_bench.py            # Overhead messen, Gate prüfen (Exit 0/1/2)
python3 tests/latency_bench.py --json      # maschinenlesbar (für CI / Agenten)
python3 tests/latency_bench.py --roundtrip --sample /pfad/zum/entbehrlichen-fixture
```

`--roundtrip` ist mutierend und verlangt deshalb immer ein ausdrücklich gewähltes, entbehrliches
Datei-Fixture innerhalb einer registrierten Syncwurzel. Der Benchmark liest den Anfangszustand,
prüft jeden Einzellauf und stellt den verifizierten Zustand auch nach einem Fehler im `finally`
wieder her. Ohne sicher ermittelbaren Zustand führt er keine blinde Gegenoperation aus.

Die deterministische Suite (Fake-Socket, Rename-Transport, Parser, Benchmark und isolierter
Installer) läuft mit:

```bash
PYTHONDONTWRITEBYTECODE=1 /usr/bin/python3 -m unittest discover -s tests -p 'test_*.py' -v
```

Exit-Codes: `0` Gate grün · `1` Overhead über Schwelle (Standard 1,0 s) oder falscher Zustand ·
`2` Voraussetzung fehlt (kein Client/Transport — `ncpin doctor` muss zuerst grün sein).

## Voraussetzungen

- macOS, laufender Nextcloud-Desktop-Client mit Sync-Ordner im **Virtual-Files-Modus** (`suffix`).
  Clients bis v33 steuert ncpin über die Socket-API, v34+ über den Rename-Transport.
- python3 ≥ 3.7 — keine externen Abhängigkeiten. Das mit macOS gelieferte System-Python
  (`/usr/bin/python3`) reicht; die Droplet-Apps rufen genau dieses auf.
- ncpin löst Pfade einschließlich symbolischer Links auf und prüft vor dem
  Zugriff, ob das Ziel in einem registrierten Nextcloud-Ordner liegt.

## Umgang mit Daten

ncpin übergibt den Auftrag lokal an Nextcloud. Der Nextcloud-Client übernimmt
Downloads und Synchronisation. Für die Prüfung von Umbenennungen legt ncpin
eine temporäre Kopie des Sync-Journals an und entfernt sie beim regulären
Abschluss. Die Diagnose `ncpin doctor --json` kann lokale Ordner- und
Konfigurationspfade enthalten.

## Lizenz

Für ncpin gilt die [MIT-Lizenz](LICENSE). Ein Build aus diesem Checkout legt
eine Kopie unter `Contents/Resources/LICENSE` in beide App-Bundles.
