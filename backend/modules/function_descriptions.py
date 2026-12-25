"""Fachlicher Funktionsumfang der Module für den technischen Katalog."""

FUNCTION_DESCRIPTIONS = {
    "customers": [
        "Kundenprofile mit Kontaktdaten und Anschriften führen und vorhandene Kunden wiedererkennen.",
        "Änderungen an Kundenmerkmalen historisieren und zugehörige Verträge berücksichtigen.",
    ],
    "products": [
        "Produkte und Versionen mit Leistungsinhalten und Gültigkeitszeiträumen beschreiben.",
        "Beiträge aus Tarifparametern berechnen sowie Annahmeregeln und Fristen bereitstellen.",
    ],
    "offers": [
        "Bedarf und mögliche Tarife für die Beratung zusammenstellen.",
        "Beitragsberechnungen als befristetes Angebot speichern und genau einmal in einen Antrag überführen.",
    ],
    "policies": [
        "Anträge prüfen und angenommene Anträge in Policen überführen.",
        "Vertragsänderungen, Stornos und fachliche Gültigkeitszeiträume historisieren.",
    ],
    "claims": [
        "Schadenmeldungen aus Portal und Sachbearbeitung mit Schadennummer und Teilschäden erfassen und ergänzen.",
        "Vertrag am Schadentag und Versicherungsschutz je Teilschaden feststellen und Änderungen der Zuordnung begründen.",
        "Schäden prüfen und je Teilschaden mit Betrag und Begründung entscheiden.",
        "Reserven je Teilschaden pauschal nach Sparte und Produkt bilden und anpassen.",
        "Zahlungen vorschlagen, durch eine zweite Person freigeben und Rückzahlungen buchen.",
        "Automatische Auswertung der Angaben ist geplant.",
    ],
    "disputes": [
        "Einsprüche gegen Entscheidungen zu Schaden, Vertrag, Beitrag, Rechnung, Mahnung und Antrag sowie Beschwerden aufnehmen.",
        "Eingang bestätigen, Antwortfrist setzen und eine unbeteiligte Person zuweisen, überfällige Fälle melden.",
        "Mahnung und Kündigung wegen bestrittener Beträge und die Löschung der Daten bis zum Ende des Falls anhalten.",
        "Prüfpunkte mit Belegen und Fundstellen bewerten, entscheiden, die Abhilfe im selben Schritt ausführen und begründet antworten.",
    ],
    "billing": [
        "Fällige Beiträge und Rechnungen aus Vertragsdaten ableiten.",
        "Zahlungseingänge und Erstattungen den jeweiligen Forderungen zuordnen.",
        "Zahlweise mit Raten vereinbaren und Lastschriftmandate ohne Einzug verwalten.",
    ],
    "documents": [
        "Dokumente Vorgängen und Verträgen zuordnen.",
        "Neue Dokumente im Kundenportal oder simuliert per Post zustellen und jeden Versuch protokollieren.",
        "Vorlagen für Schreiben bereitstellen und Korrespondenz nachvollziehbar abbilden.",
    ],
    "access": [
        "Fachliche Zuständigkeiten und Rollen im Prozessmodell beschreiben.",
        "Vorgesehene Freigaben und fachliche Regeln dokumentieren.",
    ],
    "analytics": [
        "Bearbeitungsstände in operativen Übersichten zusammenfassen.",
        "Kennzahlen und zeitliche Entwicklungen für Auswertungen bereitstellen.",
    ],
    "law-compliance-reporting": [
        "Gesetze und EU-Rechtsakte abrufen und ihre Fassungen je Vorschrift nachvollziehbar führen.",
        "Prozesse anhand hinterlegter Regeln bewerten und Prüfergebnisse dokumentieren.",
        "Berichtsentwürfe für die fachliche Prüfung durch Verantwortliche erstellen.",
    ],
    "ai": [
        "Optional Zusammenfassungen und Vorschläge für fachliche Aufgaben bereitstellen.",
        "Vorschläge zur menschlichen Prüfung nachvollziehbar darstellen.",
    ],
}
