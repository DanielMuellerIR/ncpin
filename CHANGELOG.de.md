# Änderungen im Quellcode

[English](CHANGELOG.md) · [Übersicht](README.de.md)

`ncpin --version` zeigt die Version des ausgeführten Programms.

## 1.4.2 (2026-12-28)

Beide macOS-Apps enthalten den vollständigen Text der MIT-Lizenz.

## 1.4.1 (2026-12-27)

Der Installer schützt beim Bauen vor ausgetauschten Kopierzielen und räumt nach einem Abbruch auf. Jeder
Release-Versuch hat ein eigenes Verzeichnis. Meldet der Installer einen Wiederherstellungspfad,
bleibt er beim nächsten Versuch erhalten.

Die beiden Apps und die Schnellaktionen verwenden dieselbe Rückfrage zur Speicherfreigabe.
„Abbrechen“ bleibt vorausgewählt. Bei Baskisch als erster Sprache erscheinen nun auch die
Finder-Namen auf Englisch. Fehlen für eine Sprache Ressourcen im Bundle, kann macOS für diese Namen
eine weitere bevorzugte Sprache wählen.

## 1.4.0 (2026-12-26)

ncpin ergänzt Englisch in beiden Apps, den Finder-Schnellaktionen, der CLI und dem Installer. Steht
Deutsch in den macOS-Spracheinstellungen an erster Stelle, verwendet ncpin Deutsch. Sonst verwendet
es Englisch. Nach einer Änderung der Systemsprache genügt ein Neustart. Bestehende Installationen
erhalten die zweisprachigen Apps und Schnellaktionen einmalig über `./install.sh`. Die Dateipfade
behalten die Namen `Lokal halten` und `Speicher freigeben`, damit vorhandene Verknüpfungen
funktionieren.

Befehle, Optionen, JSON-Schlüssel, Zustandswerte und Fehlercodes bleiben in beiden Sprachen gleich.
Das JSON-Feld `error` enthält eine übersetzte Meldung. Skripte sollten den Exit-Code und, falls
vorhanden, `error_code` auswerten.

## 1.3.18 (2026-12-08)

Der Installer erhält bei fehlgeschlagener Vorbereitung fremde Dateien. Die macOS-App zeigt den
Grund für eine fehlgeschlagene Speicherfreigabe eines Ordners an. Der Latenztest läuft auch mit Python 3.7 und 3.8.

## 1.3.17 (2026-12-07)

Das Release-Skript lässt pro Checkout einen Lauf zu und stellt nach einem fehlgeschlagenen
Austausch der vorbereiteten Apps und Schnellaktionen den bisherigen Satz wieder her. Der
Latenztest vergleicht jede Ordnerliste mit den erwarteten Namen.

## 1.3.16 (2026-12-07)

ncpin bietet in „Lokal halten“ für eine einzelne Datei mit veraltetem Platzhalter den direkten Download
über Nextcloud an. „Speicher freigeben“ erkennt eine bereits umbenannte, noch vollständige Datei
anhand des Sync-Journals als laufenden Auftrag.

## 1.3.15 (2026-11-12)

Der Installer erhält ausgetauschte Zwischenstände bei der Bereinigung und unterstützt den Stage-Bau mit modernen
Python-Versionen.

## 1.3.14 (2026-11-10)

ncpin lässt die beiden Apps die Übergabe des Pin-Auftrags bestätigen; Nextcloud arbeitet anschließend im
Hintergrund weiter. Die Apps warten nicht mehr auf fertige Downloads und melden keinen
Wartezeitfehler bei weiterlaufender Synchronisation. Prüf- und Übergabefehler werden weiterhin
angezeigt; die CLI behält `--wait`.

## 1.3.13 (2026-11-10)

Der Installer räumt unveröffentlichte Stage-Kopien nach Buildfehlern oder Unterbrechungen auf und prüft vor dem
Entfernen erneut Verzeichnisgrenzen und Artefaktidentität. Hat der Austausch bereits stattgefunden,
erhält ein fehlgeschlagener Build den Altstand und meldet dessen Wiederherstellungspfad.

## 1.3.12 (2026-11-09)

ncpin akzeptiert Socket-Syncwurzeln nur aus mit Zeilenumbruch abgeschlossenen `REGISTER_PATH`-Datensätzen.
Ein abgeschnittener Handshake kann kein Elternverzeichnis außerhalb der eigentlichen Syncwurzel
freigeben.

## 1.3.11

Der Installer bindet Staging-Schreibzugriffe an das geöffnete Ausgabeverzeichnis und lehnt Verzeichnisänderungen
während des Builds ab. Pin-Aktionen akzeptieren APFS-Schreibungsvarianten auch in der konfigurierten
Syncwurzel. Unvollständige Socket-Flagfelder lösen kein `toggle` aus; Wartezeiten müssen positiv und
endlich sein. Ordnernamen behalten im Picker ihren Suffix, damit die Rekursionsbestätigung greift.
Der Releaseabschluss lehnt ein Verzeichnis am DMG-Pfad ab und erhält das geprüfte Image, falls der
Austausch scheitert.

## 1.3.10

ncpin bindet jede registrierte Syncwurzel an ihren ursprünglichen Ort und ihre Dateisystemidentität,
akzeptiert gültige APFS-Schreibungsvarianten und liest Ordnerlisten über einen geprüften
Verzeichnisdeskriptor. Staging darf installierte Artefakte nicht überlappen; Uninstall prüft den
Besitz nach dem Isolieren eines Ziels erneut. Quick Actions erhalten den CLI-Exitcode; ein
fehlgeschlagener Release-Build erhält das vorherige DMG.

## 1.3.9

ncpin verarbeitet auch Unicode-Schreibungsvarianten, die nach dem Groß-/Kleinschreibungsabgleich erneut
normalisiert werden müssen. Wird eine Installation nach einem atomaren Austausch unterbrochen,
erkennt der Installer den erfolgten Austausch auch bei beendetem Helfer und stellt den Altstand
wieder her, einschließlich mit `--force` ersetzter fremder Ziele.

## 1.3.8

ncpin ordnet anders geschriebene Dateinamen dem richtigen Hardlink zu, begrenzt Ordnerstichproben anhand
aller Einträge und rollt unterbrochene Installationsaustausche zurück.

## 1.3.7

Die Version korrigiert die deutschen App- und Quick-Action-Texte, einschließlich der Umlaute im Ordner-Picker.
