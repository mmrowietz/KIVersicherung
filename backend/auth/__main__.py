"""Verwaltung lokaler Konten: python3 -m backend.auth --help"""
import argparse
import getpass
import sys

from ..database.store import open_store
from ..modules.customers import repository as customers
from .service import ROLES, create_user, disable_user, list_users


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python3 -m backend.auth")
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create", help="Konto anlegen, das Passwort wird abgefragt")
    create.add_argument("username")
    create.add_argument("--role", action="append", required=True, choices=ROLES)
    create.add_argument("--customer-id")
    create.add_argument("--password-stdin", action="store_true")
    commands.add_parser("list", help="Konten anzeigen")
    commands.add_parser("customers", help="Kunden-IDs anzeigen")
    disable = commands.add_parser("disable", help="Konto sperren und Sitzungen beenden")
    disable.add_argument("username")
    args = parser.parse_args(argv)
    try:
        if args.command == "create":
            if args.customer_id:
                with open_store() as db:
                    if args.customer_id not in {c["id"] for c in customers.list_customers(db)}:
                        raise ValueError("Kunde nicht gefunden.")
            if args.password_stdin:
                password = sys.stdin.readline().rstrip("\n")
            else:
                password = getpass.getpass("Passwort: ")
                if password != getpass.getpass("Passwort wiederholen: "):
                    raise ValueError("Die Passwörter stimmen nicht überein.")
            create_user(args.username, password, args.role, args.customer_id)
            print("Konto angelegt.")
        elif args.command == "disable":
            disable_user(args.username)
            print("Konto gesperrt.")
        elif args.command == "list":
            for user in list_users():
                print(user["username"], user["roles"], user["customer_id"] or "-",
                      "gesperrt" if user["disabled_at"] else "aktiv")
        else:
            with open_store() as db:
                for customer in customers.list_customers(db):
                    print(customer["id"], customer["first_name"], customer["last_name"])
    except ValueError as error:
        parser.exit(1, f"Fehler: {error}\n")


if __name__ == "__main__":
    main()
