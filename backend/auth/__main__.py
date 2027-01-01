"""Verwaltung lokaler Konten: python3 -m backend.auth --help"""
import argparse
import getpass
import json
import sys

from ..database import personnel_store
from ..database.store import open_store
from ..modules.customers import repository as customers
from .service import ROLES, create_user, disable_user, enable_user, list_users, reset_password, reset_second_factor, set_roles


def _read_password(from_stdin):
    if from_stdin:
        return sys.stdin.readline().rstrip("\n")
    password = getpass.getpass("Passwort: ")
    if password != getpass.getpass("Passwort wiederholen: "):
        raise ValueError("Die Passwörter stimmen nicht überein.")
    return password


def _check_customer(customer_id):
    if customer_id:
        with open_store() as db:
            if customer_id not in {c["id"] for c in customers.list_customers(db)}:
                raise ValueError("Kunde nicht gefunden.")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python3 -m backend.auth")
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create", help="Konto anlegen, das Passwort wird abgefragt")
    create.add_argument("username")
    create.add_argument("--role", action="append", required=True, choices=ROLES)
    create.add_argument("--customer-id")
    create.add_argument("--password-stdin", action="store_true")
    commands.add_parser("list", help="Konten anzeigen")
    staff = commands.add_parser("personnel", help="Personaldatei einlesen (JSON-Liste)")
    staff.add_argument("file")
    commands.add_parser("customers", help="Kunden-IDs anzeigen")
    disable = commands.add_parser("disable", help="Konto sperren und Sitzungen beenden")
    disable.add_argument("username")
    enable = commands.add_parser("enable", help="Gesperrtes Konto freigeben")
    enable.add_argument("username")
    roles = commands.add_parser("roles", help="Rollen eines Kontos vollständig neu setzen")
    roles.add_argument("username")
    roles.add_argument("--role", action="append", required=True, choices=ROLES)
    roles.add_argument("--customer-id")
    password = commands.add_parser("password", help="Passwort neu setzen und Sitzungen beenden")
    password.add_argument("username")
    password.add_argument("--password-stdin", action="store_true")
    factor = commands.add_parser("second-factor", help="Zweiten Faktor entfernen, etwa nach dem Verlust des Geräts")
    factor.add_argument("username")
    args = parser.parse_args(argv)
    try:
        if args.command == "create":
            _check_customer(args.customer_id)
            create_user(args.username, _read_password(args.password_stdin), args.role, args.customer_id)
            print("Konto angelegt.")
        elif args.command == "roles":
            _check_customer(args.customer_id)
            set_roles(args.username, args.role, args.customer_id)
            print("Rollen gesetzt.")
        elif args.command == "password":
            reset_password(args.username, _read_password(args.password_stdin), must_change=False)
            print("Passwort gesetzt.")
        elif args.command == "second-factor":
            reset_second_factor(args.username)
            print("Zweiter Faktor entfernt. Er ist bei der nächsten Anmeldung neu einzurichten.")
        elif args.command == "enable":
            enable_user(args.username)
            print("Konto freigegeben.")
        elif args.command == "disable":
            disable_user(args.username)
            print("Konto gesperrt.")
        elif args.command == "personnel":
            with open(args.file, encoding="utf-8") as source:
                count = personnel_store.import_file(json.load(source), "cli")
            print(f"{count} geänderte Stände gespeichert. Konten folgen mit dem Tageslauf.")
        elif args.command == "list":
            for user in list_users():
                print(user["username"], user["roles"], user["customer_id"] or "-",
                      "gesperrt" if user["disabled_at"] else "aktiv")
        else:
            with open_store() as db:
                for customer in customers.list_customers(db):
                    print(customer["id"], customer["first_name"], customer["last_name"])
    except (OSError, ValueError) as error:
        parser.exit(1, f"Fehler: {error}\n")


if __name__ == "__main__":
    main()
