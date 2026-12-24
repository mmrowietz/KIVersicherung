"""Zustände, zwischen denen Geschäftsvorfälle vermitteln, und die Übergänge als Pfade.

Zustände werden aus gespeicherten Daten abgeleitet und nicht zusätzlich gespeichert. Jeder Pfad hat einen festen Schlüssel.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class State:
    code: str
    label: str
    description: str


@dataclass(frozen=True)
class Subject:
    """Gegenstand, dessen Zustand sich durch Vorgänge ändert."""
    code: str
    label: str
    states: tuple[State, ...]
    note: str = ""  # Übergänge, die nicht über den Katalog laufen

    def describe(self):
        return {"code": self.code, "label": self.label, "note": self.note,
                "states": [{"code": s.code, "label": s.label, "description": s.description} for s in self.states]}


SUBJECTS = {item.code: item for item in (
    Subject("contract", "Vertrag", (
        State("active", "Aktiv", "Vertrag läuft, kein Ende durch Kündigung, Todesfall oder abgelehnte Verlängerung erfasst."),
        State("expiring", "Läuft aus", "Verlängerung abgelehnt, der Vertrag endet zum vereinbarten Tag."),
        State("cancelled_customer", "Vom Kunden gekündigt", "Vertragsende durch den Kunden erfasst, auch wenn es noch bevorsteht."),
        State("cancelled_insurer", "Vom Versicherer gekündigt", "Vertragsende durch den Versicherer erfasst, auch wenn es noch bevorsteht."),
        State("ended_death", "Durch Todesfall beendet", "Vertrag endet mit Ablauf des Todestags."),
    ), "Vertragsbeginn, Widerruf des Antrags, Rücknahme einer Kündigung, Umzug und Änderungen der Familie laufen noch nicht "
       "über den Katalog."),
    Subject("payment_frequency", "Zahlweise", (
        State("yearly", "Jährlich", "Eine Rate je Versicherungsjahr."),
        State("quarterly", "Vierteljährlich", "Vier Raten je Versicherungsjahr."),
        State("monthly", "Monatlich", "Zwölf Raten je Versicherungsjahr."),
    ), "Neue Verträge beginnen mit jährlicher Zahlweise."),
    Subject("mandate", "Lastschriftmandat", (
        State("none", "Kein Mandat", "Der Kunde hat für diesen Vertrag noch kein Mandat erteilt."),
        State("active", "Gültig", "Mandat ist erteilt und verwendbar."),
        State("suspended", "Ruht", "Mandat wird wegen einer Todesfallmeldung nicht verwendet."),
        State("ended", "Beendet", "Mandat ist widerrufen oder endete mit dem Wechsel des Versicherungsnehmers."),
    )),
    Subject("dunning", "Mahnungen", (
        State("enabled", "Möglich", "Überfällige Rechnungen werden gemahnt."),
        State("paused", "Angehalten", "Mahnungen gegen den Kunden ruhen wegen einer Todesfallmeldung."),
    ), "Mahnstufen und Mahnsperren gehören zum Mahnverfahren und laufen nicht über den Katalog."),
    Subject("portal_access", "Portalzugang", (
        State("open", "Offen", "Der Kunde kann das Kundenportal nutzen."),
        State("locked", "Gesperrt", "Der Zugang ist wegen einer Todesfallmeldung gesperrt."),
    ), "Eine eingeschränkte Verarbeitung nach Datenschutzrecht sperrt den Zugang ebenfalls und läuft nicht über den Katalog."),
    Subject("claim_item", "Teilschaden", (
        State("none", "Nicht gemeldet", "Teilschaden ist noch nicht erfasst."),
        State("reported", "Gemeldet", "Deckung ist geprüft, noch niemand bearbeitet den Schaden."),
        State("in_review", "In Prüfung", "Eine Person prüft den Schaden, es gilt keine Entscheidung."),
        State("payable", "Zahlung offen", "Eine Leistung ist entschieden und noch nicht vollständig gezahlt."),
        State("reclaim", "Rückforderung offen", "Es wurde mehr gezahlt als zuletzt entschieden."),
        State("closed", "Abgeschlossen", "Entschieden, nichts mehr zu zahlen oder zurückzufordern."),
    ), "Ergänzungen und Notizen ändern den Zustand nicht."),
    Subject("claim_payment", "Schadenzahlung", (
        State("none", "Nicht vorgeschlagen", "Es gibt noch keinen Zahlungsvorschlag."),
        State("pending", "Wartet auf Freigabe", "Vorschlag wartet auf eine zweite Person."),
        State("approved", "Gezahlt", "Zahlung ist freigegeben und gebucht."),
        State("outdated", "Überholt", "Die Entscheidung hinter dem Vorschlag gilt nicht mehr."),
    ), "Die Ablehnung eines Vorschlags läuft nicht über den Katalog."),
)}


@dataclass(frozen=True)
class Transition:
    """Von jedem Startzustand führt ein Pfad zum Endzustand. Ohne ``target`` bleibt der Startzustand bestehen."""
    subject: str
    sources: tuple[str, ...]
    target: str | None = None
    condition: str = ""

    def __post_init__(self):
        states = {state.code for state in SUBJECTS[self.subject].states} if self.subject in SUBJECTS else set()
        if not self.sources or len(set(self.sources)) != len(self.sources) or not set(self.sources) <= states \
                or (self.target is not None and self.target not in states):
            raise ValueError("Ein Übergang benötigt einen bekannten Gegenstand und bekannte Zustände.")

    def pairs(self):
        return [(source, self.target or source) for source in self.sources]


def paths(event_code, transitions):
    """Alle Pfade eines Vorfalls. ``step`` nennt den Übergang, zu dem ein Pfad gehört."""
    result = [{"key": f"{t.subject}.{source}>{event_code}>{t.subject}.{target}", "subject": t.subject, "from": source, "to": target,
               "unchanged": t.target is None, "condition": t.condition, "step": step}
              for step, t in enumerate(transitions) for source, target in t.pairs()]
    if len({path["key"] for path in result}) != len(result):
        raise ValueError("Jeder Pfad eines Vorfalls darf nur einmal vorkommen.")
    return result
