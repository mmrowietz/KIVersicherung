"""Übernimmt neue Gutachten aus dem Repository in die Rechtsdatenbank: python3 -m backend.jobs.legal_opinions [--check] [Kennung …]

Der Server tut das beim Start und nach jedem Abgleich der Rechtsquellen. Ein Text mit einem falschen Zitat oder einer fehlenden Quelle
wird nicht übernommen, der nächste Lauf versucht es erneut.
"""
import argparse

from ..database import clock, legal_store, oversight_store
from ..modules.law_compliance_reporting.legal.opinions import RULESET
from ..modules.oversight.register import OPINIONS
from ..processes import opinions


def texts(codes=None):
    """Lesbare Texte und je Kennung der Grund, warum einer nicht lesbar ist."""
    found, unreadable = {}, {}
    for code in codes or opinions.SCOPES:
        try:
            if text := opinions.read(code):
                found[code] = text
        except ValueError as error:
            unreadable[code] = str(error)
    return found, unreadable


def obstacles(codes=None):
    found, unreadable = texts(codes)
    return unreadable | legal_store.opinion_obstacles(found, clock.today())


def take_over(codes=None):
    """Übernimmt jeden neuen Text für sich. Liefert die übernommenen Kennungen und die Hindernisse."""
    found, failed = texts(codes)
    taken = []
    for code in legal_store.new_opinions(found):
        try:
            if legal_store.take_over_opinion(code, found[code], now=clock.utc_now(), today=clock.today()):
                taken.append(code)
        except ValueError as error:
            failed[code] = str(error)
    return taken, failed


def run():
    """Lauf im Server. Ein Fehler hält ihn nicht auf."""
    try:
        if not oversight_store.may_run(OPINIONS, RULESET):
            return
        taken, failed = take_over()
    except Exception as error:
        print(f"Gutachten: Übernahme fehlgeschlagen: {type(error).__name__}: {error}", flush=True)
        return
    if taken:
        print(f"Gutachten übernommen: {', '.join(taken)}.", flush=True)
    if failed:
        print(f"Gutachten nicht übernommen: {', '.join(failed)}. Die Gründe stehen in der Webapp.", flush=True)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python3 -m backend.jobs.legal_opinions", description="Prüft Gutachten und übernimmt sie in die Rechtsdatenbank.")
    parser.add_argument("codes", nargs="*", metavar="KENNUNG", help="Nur diese Gutachten, etwa B12")
    parser.add_argument("--check", action="store_true", help="Nur prüfen, nichts speichern")
    options = parser.parse_args(argv)
    if unknown := set(options.codes) - set(opinions.SCOPES):
        parser.error("Unbekanntes Gutachten: " + ", ".join(sorted(unknown)))
    if options.check:
        failed, current = obstacles(options.codes), opinions.subjects()
        for code, text in texts(options.codes)[0].items():
            if text.subject != current[code]:
                failed.setdefault(code, f"Der Text ist für andere Vorgänge geschrieben, heutige Prüfsumme: {current[code]}.")
        for code in options.codes:
            print(f"{code}: Prüfsumme des Gegenstands {current[code]}")
    else:
        taken, failed = take_over(options.codes)
        print(f"Übernommen: {', '.join(taken) or 'keines'}.")
    for code, reason in failed.items():
        print(f"{code}: {reason}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
