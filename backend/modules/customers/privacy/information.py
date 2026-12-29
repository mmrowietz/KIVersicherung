"""Pflichtangaben zur Auskunft nach Art. 15 Abs. 1 und 2 DSGVO. Eine Änderung am Text braucht eine neue Fassung.

Empfänger und Quellen beschreiben die Demo. In einem echten Betrieb nennt die Auskunft die tatsächlichen Empfänger.
"""
from . import retention

VERSION = "auskunft-angaben-v1"


def sections():
    rules = retention.RULES
    return [
        {"title": "Wofür wir Ihre Daten verarbeiten", "text": [
            "Angebot, Antrag, Vertrag, Beitrag, Zahlung und Schaden: um Ihren Vertrag zu schließen und zu erfüllen (Art. 6 Abs. 1 Buchst. b DSGVO).",
            "Aufbewahrung, Steuer und Aufsicht: weil Gesetze es verlangen (Art. 6 Abs. 1 Buchst. c DSGVO).",
            "Sicherheit des Portals, Forderungen und Messung der Bedienung: aus berechtigtem Interesse (Art. 6 Abs. 1 Buchst. f DSGVO).",
            "Sofortbearbeitung von Schäden durch KI: nur mit Ihrer Einwilligung (Art. 6 Abs. 1 Buchst. a DSGVO)."]},
        {"title": "Welche Arten von Daten wir verarbeiten", "text": [
            "Name, Anschrift, E-Mail-Adresse und Geburtsdatum, Angaben zu Haushalt und Risiko, Verträge, Rechnungen, Zahlungen, Bankverbindung, Schäden, "
            "Schreiben und Nachrichten sowie Angaben zu Konto und Anmeldungen. Die Kopie führt sie einzeln auf."]},
        {"title": "Wer Ihre Daten erhält", "text": [
            "In dieser Demo niemand außerhalb des Versicherers. Schreiben, E-Mails und Zahlungen sind simuliert.",
            "Führen wir ein Gerichtsverfahren, erhalten Gericht und Gegenseite die nötigen Angaben.",
            "Wir übermitteln keine Daten in Länder außerhalb der Europäischen Union."]},
        {"title": "Wie lange wir Ihre Daten speichern", "text": [
            f"Verträge: {rules.contract_years} Jahre nach dem Jahr, in dem der Vertrag und alle Vorgänge dazu enden.",
            f"Anträge ohne Vertrag: {rules.application_years} Jahre nach dem Jahr der Entscheidung.",
            f"Anmeldungen und Codes zum Einrichten des Zugangs: {rules.security_days} Tage. Sicherungen: {rules.backup_days} Tage.",
            "Ein offener Streit oder Schaden verlängert die Zeit bis zu seinem Ende."]},
        {"title": "Welche Rechte Sie haben", "text": [
            "Sie können falsche Daten berichtigen lassen, die Löschung verlangen und die Verarbeitung einschränken lassen.",
            "Sie können der Verarbeitung aus berechtigtem Interesse widersprechen und eine Einwilligung jederzeit widerrufen.",
            "Daten, die Sie uns selbst gegeben haben, erhalten Sie mit dieser Datei in einem maschinenlesbaren Format.",
            "Sie können sich bei einer Datenschutzaufsichtsbehörde beschweren."]},
        {"title": "Woher Ihre Daten stammen", "text": [
            "Von Ihnen selbst und aus der Bearbeitung Ihrer Verträge. Angaben zu einem Schaden können von anderen Beteiligten stammen. "
            "Bei einer Übertragung kommen Angaben vom bisherigen Versicherungsnehmer."]},
        {"title": "Wo eine Regel ohne Person entscheidet", "text": [
            "Anträge: Eine Regel prüft Alter und die zulässige Zahl gleichartiger Verträge. Sie kann den Antrag ablehnen.",
            "Beiträge: Eine Regel berechnet sie aus Alter, Postleitzahl, Familienstand und Kinderzahl. Jede Angabe hat im Tarif einen festen Faktor, die Faktoren werden multipliziert.",
            "Mahnungen, Zahlungsaufschub, Widerrufe und Anliegen zu Ihren Daten: Feste Merkmale wie Fristen und offene Beträge entscheiden.",
            "Jede dieser Entscheidungen steht in der Kopie mit Regel und Ergebnis. Sie können jede anfechten. Dann entscheidet eine Person."]},
    ]
