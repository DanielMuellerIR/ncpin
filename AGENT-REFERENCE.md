# Technische Arbeitsreferenz

## Apps und Finder

`install.sh` baut zwei Apps mit stabilen Bundle-IDs. Beide tragen eine Kopie der
CLI in `Contents/Resources/ncpin`; das AppleScript löst sie über `path to me`
bundle-relativ auf und startet sie mit `/usr/bin/python3`. In einer
ausgelieferten App darf nie ein absoluter Pfad des Build-Macs stehen — sonst ist
ein aus dem DMG gezogenes Droplet auf einem fremden Mac funktionslos. Die Kopie
muss vor dem Signieren im Bundle liegen, sonst ist sie nicht versiegelt. Folge:
Eine installierte App folgt nicht automatisch dem Repo-Stand der CLI; eine
geänderte CLI erreicht sie erst mit dem nächsten `install.sh`-Lauf.

`on open` verarbeitet gedroppte Pfade ohne Finder-AppleEvents und ist der
robusteste GUI-Pfad.
`on run` verwendet bei vorhandener Finder-Auswahl diese; sonst fragt es genau
einmal den Ordner des vordersten Finderfensters ab und zeigt die Ausgabe von
`ncpin list` als Mehrfachauswahl.

AppleEvents sind optional und fehleranfällig:

- ohne TCC-Freigabe kann Finder mit -1743 ablehnen;
- ein defektes Finder-Subsystem kann mit -1712 timeouten;
- kein Finderfenster und verweigerte Freigabe sind getrennte Fälle;
- Zeitbegrenzung erhalten, nicht endlos warten;
- Fehlertext darf den Nutzer auf CLI/Droplet als sicheren Fallback verweisen.

Die Apps rufen `/usr/bin/python3` in einer minimalen Umgebung auf. Ein grüner
Test im Login-Python beweist daher nicht, dass LaunchServices funktioniert.

Von `osacompile` erzeugte Asset-Kataloge können ein manuell eingesetztes Icon
überdecken. Wenn eigene `.icns` verwendet werden, müssen `Assets.car`,
`CFBundleIconName` und `CFBundleIconFile` konsistent sein. Signieren immer als
letzten inhaltsändernden Buildschritt ausführen.

## Bauen und testen

Sichere, nicht mutierende Grundprüfung:

```bash
/usr/bin/python3 -m py_compile ncpin quickactions/make_quickaction.py tests/latency_bench.py
env -i PATH=/usr/bin:/bin /usr/bin/python3 ./ncpin --help
env -i PATH=/usr/bin:/bin /usr/bin/python3 ./ncpin doctor --json
python3 tests/latency_bench.py --json
```

`latency_bench.py` gibt 0 bei grünem Gate, 1 bei Korrektheits-/Latenzregression
und 2 bei fehlendem Client, Socket oder Sample zurück. Exit 2 ist kein Erfolg,
aber ein Umgebungsblocker.

Testumfang nach Änderung:

- Protokoll/Pfade: Fake-Unix-Socket mit fragmentierten Bursts, mehreren Roots,
  Symlinks, `..`, Suffixvarianten, unbekanntem Zustand und Timeout.
- CLI: System-Python, gemischte Optionspositionen, JSON-Schema und alle
  Exit-Codes.
- Latenz: Fixture-Socket für deterministische Regression plus echter Bench,
  sofern der Client läuft.
- Apps: generierte AppleScript-App gegen System-Python; Droplet ohne Finder-
  Events und Toolbarpfad mit Ablehnung/Timeout.
- Quick Action: generiertes Workflow-Bundle und Services-Registrierung prüfen;
  sichtbare Finder-Anzeige bleibt ein Gerätetest.
- Installer: idempotentes Install in Testziel, Signaturreihenfolge, Plist/Icon
  und Uninstall-Grenzen.

`--roundtrip` ist mutierend: Es hydriert und dehydriert eine Datei und kann den
ursprünglichen Zustand verändern. Nur auf einem ausdrücklich gewählten,
entbehrlichen Fixture ausführen und anschließend den vorher gelesenen Zustand
wiederherstellen. Nie automatisch die erste echte Nutzerdatei verwenden.

Ein Timeout beweist bei fire-and-forget nichts: Bleibt der Zustand während des
Wartens unverändert, kann der Client den Befehl trotzdem später ausführen und das
Fixture nachträglich umstellen. Ein mutierender Test darf den Ausgangszustand
deshalb nicht nur „erwarten", sondern muss ihn aktiv erneut beauftragen und seine
Wiederherstellung pollen, bevor er als aufgeräumt gilt.

## Signatur, Notarisierung und TCC

Stabile Bundle-ID plus stabile Developer-ID-Signatur erhalten TCC-Identität über
Rebuilds. Ad-hoc-Signaturen wechseln ihren Codehash und sind nur lokaler Fallback;
sie können erneute Automation-Prompts auslösen.

`install.sh` erkennt eine konfigurierte Identität, signiert mit Hardened Runtime
und Zeitstempel, notarisiert und stapelt. Identität und Notary-Profil sind
Umgebungs-/Keychainkonfiguration, keine Repo-Konstanten. Fehlt die Identität,
darf lokal ad hoc gebaut werden, aber dieser Stand ist kein öffentliches Release.

`/Applications` ist ausschließlich Bundles mit angeheftetem Notary-Ticket
vorbehalten. Die Regel ist fail-closed verdrahtet, nicht bloß dokumentiert: Ohne
Developer-ID oder mit `NCPIN_NOTARIZE=0` bricht `install.sh` mit Exit 2 ab, bevor
überhaupt gebaut wird; fehlt am fertigen Bundle das Ticket, bricht es unmittelbar
vor dem Einsetzen mit Exit 1 ab. Ad-hoc-Stände bleiben im Projektordner
(`./build.sh`) oder gehen in ein ausdrücklich gesetztes `NCPIN_APPS_DIR`.

Die Schranke gilt für **jedes** Schreibziel des Installers, nicht nur für die
Apps: `NCPIN_SERVICES_DIR` und `NCPIN_LINK_DIR` führen sonst mit Quick Actions
und CLI-Symlink am Gate vorbei. Und sie hängt an der Verzeichnisidentität, nicht
am Namen — `/System/Volumes/Data/Applications` ist über einen Firmlink dasselbe
Verzeichnis wie `/Applications`, und `:A` löst einen Firmlink nicht auf.

Ein Releaseartefakt bekommt seinen kanonischen Namen erst, wenn Signatur,
Notarisierung, Stapler und Gatekeeper grün sind. Vorher trägt es einen sichtbar
unfertigen Namen und wird im Fehler-Trap entfernt; sonst hält eine nachgelagerte
Automatisierung ein abgelehntes Image für ein fertiges Release.

Prüfungen für einen Release:

- `codesign --verify --strict --deep` für beide Apps;
- `spctl` akzeptiert Notarized Developer ID;
- `stapler validate` ist grün;
- Automation-Entitlement und stabile Bundle-IDs vorhanden;
- erster Finderzugriff zeigt genau den erwarteten macOS-Prompt;
- Droplet und CLI funktionieren auch ohne Finderfreigabe.

Secretwerte nie als Argumente oder in Logs. Vor Schlüsselbund-/Secret-Store-
Zugriff gelten die globalen Sicherheits- und Reason-Regeln.

## Performance und Socket-Lesen

Socketantworten kommen als Burst. Ein langes globales `recv()`-Timeout nach dem
ersten Paket erzeugt unnötige Grundlatenz. Der gemeinsame Burst-Reader wartet
auf das erste Paket und beendet danach bei kurzer Idle-Lücke oder Protokoll-
Sentinel. Diese Logik nicht in getrennte, unterschiedlich getimte Reader
duplizieren.

Das Latenzgate misst den realen GUI-Pfad mit sauberer Umgebung und
`/usr/bin/python3`. Es gatet Prozessstart, Handshake und Status-/List-Overhead,
nicht Netzwerkdownload. Schwelle und Median sind Regressionserkennung, kein
Versprechen über Hydrierungsdauer.

## CLI-Vertrag

Subcommands: `local`, `online`, `toggle`, `status`, `doctor`, `list`.

- `--json` liefert maschinenlesbare Ausgabe ohne Diagnosevermischung.
- Exit 0: Operation bzw. Abfrage erfolgreich.
- Exit 1: Laufzeitfehler, etwa Socket/Client/Wait-Timeout.
- Exit 2: Aufruffehler.
- Exit 3: Pfad fehlt oder liegt außerhalb registrierter Wurzeln.
- `list` liefert logische suffixlose Namen eines Ordners, zeilenweise oder JSON;
  es speist den Toolbar-Picker.
- `--wait` pollt bis Zielzustand/Timeout. Downloadzeit ist kein CLI-Overhead und
  darf nicht durch aggressives Polling kaschiert werden.

Die CLI läuft ohne externe Python-Abhängigkeiten und muss mit dem macOS-System-
Python funktionieren. Optionen zwischen Positionals werden über den vorhandenen
kompatiblen Parserpfad behandelt. Keine Syntax oder Standardbibliotheksfunktion
einführen, die nur im Homebrew-Python existiert.

## Verzeichnisstruktur

- [`README.md`](README.md) / [`README.de.md`](README.de.md): Projektüberblick.
- [`apps/icons/PROMPTS.md`](apps/icons/PROMPTS.md): Icon-Prompts.
- [`BACKLOG.md`](BACKLOG.md): verifizierte Sicherheits- und Produktarbeit.
