#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Ersetzt Installationsartefakte atomar und entfernt nur erneut geprüfte eigene Ziele.

Quelle und Ziel muessen im selben Verzeichnis/Dateisystem liegen. Existiert das
Ziel, tauscht renamex_np(RENAME_SWAP) beide Namen in einem Schritt; danach liegt
der alte Stand am Quellpfad und kann vom aufrufenden Installer entfernt werden.
Fehlt das Ziel, benennt renamex_np(RENAME_EXCL) exklusiv um: Taucht zwischen
Existenzpruefung und Rename doch noch ein fremdes Ziel auf, bricht der Kernel
mit EEXIST ab, statt es still zu ersetzen — der Installer sieht die Kollision.
"""

from contextlib import contextmanager
import ctypes
import fcntl
import json
import os
import plistlib
import shutil
import signal
import subprocess
import sys
import tempfile


RENAME_SWAP = 0x00000002
RENAME_EXCL = 0x00000004
INTERRUPTS = (signal.SIGTERM, signal.SIGHUP, signal.SIGINT)


@contextmanager
def _defer_interrupts():
    """Erst abbrechen, wenn der Rückzug alle erzeugten Namen und Identitäten kennt."""
    previous = signal.pthread_sigmask(signal.SIG_BLOCK, INTERRUPTS)
    try:
        yield
    finally:
        signal.pthread_sigmask(signal.SIG_SETMASK, previous)


def tr(de, en):
    # install.sh exportiert die gewählte Sprache für alle Teilprozesse.
    return de if os.environ.get("NCPIN_LANGUAGE") == "de" else en


def _renamex(source, destination, flags):
    """renamex_np mit Fehlerbehandlung; wirft OSError bei Misserfolg."""
    libc = ctypes.CDLL(None, use_errno=True)
    renamex = libc.renamex_np
    renamex.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint]
    renamex.restype = ctypes.c_int
    rc = renamex(os.fsencode(source), os.fsencode(destination), flags)
    if rc != 0:
        err = ctypes.get_errno()
        raise OSError(err, os.strerror(err), destination)


def atomic_replace(source, destination):
    """Ersetzt ziel durch quelle (per RENAME_SWAP wenn vorhanden, sonst RENAME_EXCL)."""
    if os.path.dirname(source) != os.path.dirname(destination):
        raise ValueError(tr("Quelle und Ziel muessen im selben Verzeichnis liegen",
                            "Source and destination must be in the same directory"))
    if not os.path.lexists(source):
        raise FileNotFoundError(source)
    if not os.path.lexists(destination):
        # Exklusiv statt os.rename: ein spaet aufgetauchtes fremdes Ziel
        # darf nicht verloren gehen (EEXIST -> Abbruch, Installer meldet).
        _renamex(source, destination, RENAME_EXCL)
        return

    _renamex(source, destination, RENAME_SWAP)


def _directory_path(fd):
    return os.fsdecode(fcntl.fcntl(fd, 50, bytes(1024)).split(b"\0", 1)[0])


def _open_directory(path, create=False, before_create=None):
    """Öffnet jede Komponente ohne Symlinks, auch beim Anlegen des Stage-Ziels."""
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open("/", flags)
    try:
        for part in path.strip("/").split("/"):
            if not part:
                continue
            try:
                child = os.open(part, flags, dir_fd=fd)
            except FileNotFoundError:
                if not create:
                    raise
                if before_create:
                    before_create(os.path.join(_directory_path(fd), part))
                os.mkdir(part, dir_fd=fd)
                child = os.open(part, flags, dir_fd=fd)
            os.close(fd)
            fd = child
        return fd
    except BaseException:
        os.close(fd)
        raise


def _physical_path(path):
    """Kernelpfad des vorhandenen Vorfahren, ergänzt um fehlende Komponenten.

    F_GETPATH vereinheitlicht auch Firmlinks, die realpath nicht auflöst.
    """
    probe = os.path.realpath(path)
    tail = []
    while not os.path.isdir(probe):
        parent, name = os.path.split(probe)
        if parent == probe:
            raise RuntimeError(tr("Verzeichnispfad nicht prüfbar: %s",
                                  "Cannot verify the directory path: %s") % path)
        tail.insert(0, name)
        probe = parent
    fd = _open_directory(probe)
    try:
        return os.path.join(_directory_path(fd), *tail)
    finally:
        os.close(fd)


def _contains(parent, child):
    return os.path.commonpath([parent, child]) == parent


def _entry_identity(path):
    try:
        status = os.lstat(path)
    except FileNotFoundError:
        return None
    return status.st_dev, status.st_ino


@contextmanager
def _checked_directory(parent_fd, name, expected):
    """Öffnet eine einzelne Komponente relativ zum geprüften Elternordner."""
    fd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent_fd)
    try:
        status = os.fstat(fd)
        if (status.st_dev, status.st_ino) != expected:
            raise RuntimeError(tr("Staging-Verzeichnis wurde ersetzt: %s",
                                  "Staging directory replaced: %s") % name)
        yield fd
    finally:
        os.close(fd)


def stage_artifacts(destination, protected, installed, sources):
    """Kopiert relativ zum fest geöffneten Stage-Verzeichnis.

    Der Arbeitsordner bindet auch ditto und rmtree an dieselbe Inode. Ein
    Austausch des ursprünglichen Pfads kann sie nicht in ein anderes Ziel
    umleiten. Vor jedem Kopieren, Austausch und Entfernen wird zusätzlich
    geprüft, ob das Verzeichnis verschoben oder ein Installationsziel ist.
    """
    destination = os.path.realpath(destination)
    sources = [os.path.abspath(source) for source in sources]
    names = [os.path.basename(source) for source in sources]

    def check_boundaries(current):
        if _contains(_physical_path(protected), current):
            raise RuntimeError(tr("--stage-only darf nicht nach %s bauen",
                                  "--stage-only cannot build in %s") % current)
        for name in names:
            output = _physical_path(os.path.join(current, name))
            for target in installed:
                entry = _physical_path(os.path.dirname(target)) + "/" + os.path.basename(target)
                resolved = _physical_path(target)
                if any(_contains(a, b) or _contains(b, a)
                       for a, b in ((entry, output), (resolved, output))):
                    raise RuntimeError(tr("--stage-only überschneidet sich mit Installationsziel %s",
                                          "--stage-only overlaps with the installation target %s") % target)

    check_boundaries(_physical_path(destination))
    fd = _open_directory(destination, create=True, before_create=check_boundaries)
    previous = os.open(".", os.O_RDONLY | os.O_DIRECTORY)
    original = _directory_path(fd)
    identity = os.fstat(fd)

    def validate():
        if _directory_path(fd) != original:
            raise RuntimeError(tr("Stage-Verzeichnis wurde verschoben — Build abgebrochen",
                                  "Staging directory moved — build canceled"))
        probe = _open_directory(destination)
        try:
            if not os.path.samestat(identity, os.fstat(probe)):
                raise RuntimeError(tr("Stage-Verzeichnis wurde ersetzt — Build abgebrochen",
                                      "Staging directory replaced — build canceled"))
        finally:
            os.close(probe)
        check_boundaries(original)

    def remove_checked(path, expected):
        validate()
        actual = _entry_identity(path)
        if actual is None:
            return
        if actual != expected:
            raise RuntimeError(tr("Zwischenstand wurde ersetzt; erhalten unter %s",
                                  "Staged item replaced and preserved at %s") %
                               os.path.join(_directory_path(fd), path))
        # Der öffentliche Stage-Name kann nach der Prüfung ausgetauscht werden.
        # Erst exklusiv in einen privaten Baum übernehmen und dort erneut prüfen.
        # Ab Python 3.12 liefert mkdtemp auch für dir="." einen absoluten Pfad.
        cleanup = os.path.basename(tempfile.mkdtemp(prefix=".ncpin-cleanup-", dir="."))
        claimed = os.path.join(cleanup, "artifact")
        try:
            _renamex(path, claimed, RENAME_EXCL)
        except BaseException:
            os.rmdir(cleanup)
            raise
        if _entry_identity(claimed) != expected:
            raise RuntimeError(tr("Zwischenstand wurde ersetzt; erhalten unter %s",
                                  "Staged item replaced and preserved at %s") %
                               os.path.join(_directory_path(fd), claimed))
        if os.path.islink(claimed) or not os.path.isdir(claimed):
            os.unlink(claimed)
        else:
            shutil.rmtree(claimed)
        os.rmdir(cleanup)

    try:
        os.fchdir(fd)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError(tr("In dieses Stage-Verzeichnis wird bereits gebaut: %s",
                                  "Another build is already using this staging directory: %s") % original) from None
        validate()
        holding = holding_identity = None

        def validate_holding():
            validate()
            if _entry_identity(holding) != holding_identity:
                raise RuntimeError(tr("Stage-Zwischenordner wurde ersetzt",
                                      "Temporary staging directory replaced"))

        prepared, exchanges = [], []
        try:
            with _defer_interrupts():
                holding = os.path.basename(tempfile.mkdtemp(prefix=".ncpin-build-", dir="."))
                holding_identity = _entry_identity(holding)
            with _checked_directory(fd, holding, holding_identity) as holding_fd:
                for source, name in zip(sources, names):
                    validate_holding()
                    artifact = os.path.join(holding, name)
                    with _defer_interrupts():
                        # Identität am zufälligen, noch unveröffentlichten Namen
                        # binden. Am bekannten Bundle-Namen nie fremde Einträge
                        # als eigene registrieren, auch nicht im Fehlerpfad.
                        try:
                            os.fchdir(holding_fd)
                            scratch = os.path.basename(tempfile.mkdtemp(prefix=".bundle-", dir="."))
                            scratch_fd = os.open(scratch, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
                            try:
                                status = os.fstat(scratch_fd)
                                new_identity = status.st_dev, status.st_ino
                                prepared.append((os.path.join(holding, scratch), name, new_identity))
                                _renamex(scratch, name, RENAME_EXCL)
                                prepared[-1] = (artifact, name, new_identity)
                            finally:
                                os.close(scratch_fd)
                        finally:
                            os.fchdir(fd)
                    # ditto führt bestehende Bäume zusammen. Ein ausgetauschter
                    # Name darf es deshalb schon beim Kopieren nicht umleiten.
                    with _checked_directory(holding_fd, name, new_identity) as bundle_fd:
                        try:
                            os.fchdir(bundle_fd)
                            subprocess.run(["/usr/bin/ditto", source, "."], check=True)
                        finally:
                            with _defer_interrupts():
                                os.fchdir(fd)
                    validate_holding()

            for artifact, target, new_identity in prepared:
                validate_holding()
                if _entry_identity(artifact) != new_identity:
                    raise RuntimeError(tr("Staging-Kopie wurde ersetzt: %s",
                                          "Staged copy replaced: %s") % target)
                old_identity = _entry_identity(target)
                exchanges.append((artifact, target, new_identity, old_identity))
                _renamex(artifact, target, RENAME_EXCL if old_identity is None else RENAME_SWAP)
                if _entry_identity(target) != new_identity or _entry_identity(artifact) != old_identity:
                    raise RuntimeError(tr("Staging-Ziel wurde ausgetauscht: %s",
                                          "Staging destination replaced: %s") % target)
            validate_holding()
        except BaseException as failure:
            if holding_identity is None:
                raise
            problems = []
            for artifact, target, new_identity, old_identity in reversed(exchanges):
                try:
                    validate_holding()
                    if _entry_identity(artifact) == new_identity:
                        continue  # Der Austausch dieses Paars fand nicht statt.
                    if _entry_identity(target) != new_identity or _entry_identity(artifact) != old_identity:
                        raise RuntimeError(tr("Staging-Ziel oder Zwischenstand wurde ersetzt: %s",
                                              "Staging destination or temporary copy replaced: %s") % target)
                    _renamex(target, artifact, RENAME_EXCL if old_identity is None else RENAME_SWAP)
                    if _entry_identity(target) != old_identity or _entry_identity(artifact) != new_identity:
                        raise RuntimeError(tr("Staging-Ziel nach Rücktausch verändert: %s",
                                              "Staging destination changed after rollback: %s") % target)
                except BaseException as cleanup_error:
                    problems.append(str(cleanup_error))
            if not problems:
                for artifact, _, new_identity in prepared:
                    try:
                        validate_holding()
                        remove_checked(artifact, new_identity)
                    except BaseException as cleanup_error:
                        problems.append(str(cleanup_error))
            if not problems:
                try:
                    validate_holding()
                    # Unbekannte Einträge gehören nicht zu diesem Build.
                    os.rmdir(holding)
                except BaseException as cleanup_error:
                    problems.append(str(cleanup_error))
            if problems:
                try:
                    recovery_path = os.path.join(_directory_path(fd), holding)
                except OSError:
                    recovery_path = os.path.join(original, holding)
                raise RuntimeError(tr("%s; Wiederherstellung unvollständig, Zwischenstand prüfen unter %s: %s",
                                      "%s. Recovery incomplete. Check the staged item at %s: %s") %
                                   (failure, recovery_path, "; ".join(problems))) from failure
            raise

        # Der ganze neue Satz ist sichtbar. Erst jetzt sind alte Bundles entbehrlich.
        for artifact, _, _, old_identity in exchanges:
            validate_holding()
            remove_checked(artifact, old_identity)
        validate_holding()
        os.rmdir(holding)
        return {"stage": (identity.st_dev, identity.st_ino),
                "items": {name: key for _, name, key in prepared}}
    finally:
        os.fchdir(previous)
        os.close(previous)
        os.close(fd)


def _owned_artifact(target, kind, owner):
    if kind == "link":
        return os.path.islink(target) and os.readlink(target) == owner
    if os.path.islink(target) or not os.path.isdir(target):
        return False
    try:
        with open(os.path.join(target, "Contents", "Info.plist"), "rb") as handle:
            return plistlib.load(handle).get("NCPINOwnerIdentifier") == owner
    except (OSError, ValueError, AttributeError):
        return False


def remove_owned(target, kind, owner):
    """Bindet ein Uninstall-Ziel vor der letzten Besitzprüfung an einen privaten Ort.

    Ein zwischen Prüfung und Verschieben ersetztes Ziel wird exklusiv
    zurückgelegt. Ist sein alter Name inzwischen belegt, bleibt es erhalten
    und der Fehler nennt den Wiederherstellungspfad.
    """
    if not os.path.lexists(target):
        return False
    original = os.lstat(target)
    if not _owned_artifact(target, kind, owner):
        return False
    holding = tempfile.mkdtemp(prefix=".ncpin-uninstall-", dir=os.path.dirname(target))
    held = os.path.join(holding, "artifact")
    try:
        _renamex(target, held, RENAME_EXCL)
        current = os.lstat(held)
        if (not os.path.samestat(original, current)
                or not _owned_artifact(held, kind, owner)):
            return False
        if kind == "link":
            os.unlink(held)
        else:
            shutil.rmtree(held)
        return True
    finally:
        if os.path.lexists(held):
            try:
                _renamex(held, target, RENAME_EXCL)
            except OSError as exc:
                raise RuntimeError(tr("Uninstall-Ziel erhalten unter %s; Rücklegen nach %s fehlgeschlagen: %s",
                                      "Item preserved at %s during uninstall. Could not restore "
                                      "it to %s: %s")
                                   % (held, target, exc))
        os.rmdir(holding)


def clean_release_stage(destination, receipt):
    """Nur die vom Installer bestätigten Bundles aus dem gebundenen Ordner entfernen."""
    fd = _open_directory(os.path.abspath(destination))
    previous = os.open(".", os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fchdir(fd)
        if _entry_identity(".") != tuple(receipt["stage"]):
            return False
        for name, identity in receipt["items"].items():
            if name in ("", ".", "..") or os.path.basename(name) != name:
                raise ValueError("Invalid bundle name")
            if _entry_identity(name) != tuple(identity):
                continue
            private = os.path.basename(tempfile.mkdtemp(prefix=".cleanup-", dir="."))
            held = os.path.join(private, "bundle")
            _renamex(name, held, RENAME_EXCL)
            if _entry_identity(held) != tuple(identity):
                return False
            shutil.rmtree(held)
            os.rmdir(private)
        return not os.listdir(fd)
    finally:
        os.fchdir(previous)
        os.close(previous)
        os.close(fd)


def main(argv):
    if argv and argv[0] == "--stage":
        separator = argv.index("--")
        receipt = stage_artifacts(argv[1], argv[2], argv[3:separator], argv[separator + 1:])
        if os.environ.get("NCPIN_RELEASE_RECEIPT") == "1":
            os.write(3, json.dumps(receipt).encode("ascii"))
        return 0
    if len(argv) == 3 and argv[0] == "--clean-release":
        return 0 if clean_release_stage(argv[1], json.loads(argv[2])) else 3
    if len(argv) == 3 and argv[0] in ("--remove-tree", "--remove-link"):
        kind = "tree" if argv[0] == "--remove-tree" else "link"
        return 0 if remove_owned(argv[1], kind, argv[2]) else 3
    if len(argv) != 2:
        sys.stderr.write(tr("Aufruf: atomic_replace.py <quelle> <ziel>\n",
                            "Usage: atomic_replace.py <source> <destination>\n"))
        return 2
    atomic_replace(argv[0], argv[1])
    return 0


if __name__ == "__main__":
    def interrupted(signum, _frame):
        raise SystemExit(128 + signum)

    for signum in INTERRUPTS:
        signal.signal(signum, interrupted)
    sys.exit(main(sys.argv[1:]))
