"""Sicherungen von Hand, vor allem zum Wiederherstellen im Notfall: python3 -m backend.jobs.backups --help

``list`` und ``restore`` brauchen die Datenbanken der Anwendung nicht.
"""
import argparse

from ..database import backups, it_store


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python3 -m backend.jobs.backups", description="Sicherungen anzeigen, erstellen, prüfen und wiederherstellen.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="Vorhandene Sicherungen, neueste zuerst")
    commands.add_parser("create", help="Jetzt sichern")
    commands.add_parser("test", help="Neueste Sicherung zur Probe wiederherstellen und vergleichen")
    restore = commands.add_parser("restore", help="In einen neuen Ordner wiederherstellen")
    restore.add_argument("name")
    restore.add_argument("folder")
    args = parser.parse_args(argv)
    try:
        if args.command == "list":
            print("\n".join(backups.names()) or "Noch keine Sicherung.")
        elif args.command == "create":
            print(f"Sicherung {it_store.back_up('cli')['folder']} erstellt.")
        elif args.command == "test":
            problems = it_store.rehearse("cli")["problems"]
            if problems:
                parser.exit(1, "Abweichungen:\n" + "\n".join(problems) + "\n")
            print("Die Probe ist bestanden.")
        else:
            if problems := backups.restore(args.name, args.folder):
                parser.exit(1, "Wiederhergestellt, aber mit Abweichungen:\n" + "\n".join(problems) + "\n")
            print(f"Wiederhergestellt und verglichen. Server mit KIV_DATA_DIR={args.folder} starten.")
    except (backups.BackupError, OSError, ValueError) as error:
        parser.exit(1, f"Fehler: {error}\n")


if __name__ == "__main__":
    main()
