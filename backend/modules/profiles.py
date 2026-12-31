"""Fachliche Modulprofile. Rollenregeln beschreiben fachliche Vorgaben, keine technische Durchsetzung."""


def obj(name, state, /, **properties):
    return {"name": name, "state": state, "properties": [
        {"name": key, "description": value} for key, value in properties.items()
    ]}


def rule(role, state, description):
    return {"role": role, "state": state, "description": description}


PROFILES = {
    "customers": {
        "objects": [
            obj("Kunde", "implemented", id="Dauerhafte Kundenkennung, vom System vergeben."),
            obj("Kundenversion", "implemented", first_name="Vorname.", last_name="Nachname.",
                street="Straße.", house_number="Hausnummer.", postal_code="Fünfstellige Postleitzahl.",
                city="Wohnort.", email="E-Mail-Adresse.", birth_date="Geburtsdatum, bei Altbeständen möglicherweise fehlend.", validity="Technischer und fachlicher Zeitraum."),
            obj("Identitätsentscheidung", "implemented", outcome="Zuordnung, Neuanlage oder Prüfentscheidung.",
                candidates="Vorgeschlagene Bestandskunden."),
            obj("Todesfallmeldung", "implemented", change_code="Schlüssel des Änderungsvorgangs.", date_of_death="Todestag, letzter versicherter Tag.", evidence="Angabe zur Meldung.",
                contact="Name und Anschrift des Ansprechpartners.", retraction="Rücknahme mit Begründung."),
            obj("Datenschutzersuchen", "implemented", kind="Auskunft oder Löschung.", outcome="Erteilt, abgelehnt oder Verarbeitung eingeschränkt.",
                measures="Einschränkung und Löschsperre mit Begründung und Aufhebung."),
            obj("Löschlauf", "implemented", items="Fällige Einträge der Vorschau.", decision="Freigabe oder Verwerfung durch einen Admin.",
                results="Ergebnis je Eintrag."),
        ],
        "restrictions": [
            rule("Kunde", "implemented", "Im Neuantrag werden Merkmale angegeben. Die Kunden-ID wird systemseitig zugeordnet."),
            rule("Sachbearbeitung", "implemented", "Änderungen benötigen Wirksamkeitsdatum und Begründung. Identitätskonflikte können geprüft werden."),
            rule("Sachbearbeitung", "implemented", "Nur sie kann einen Todesfall melden oder zurücknehmen. Bis dahin sind Änderungen für den Kunden gesperrt."),
            rule("Admin", "implemented", "Nur er kann einen Löschlauf erstellen und freigeben."),
            rule("Sachbearbeitung", "implemented", "Nur sie kann ein Geburtsdatum berichtigen. Verträge werden ab Versicherungsbeginn neu berechnet."),
        ],
    },
    "products": {
        "objects": [
            obj("Produkt", "implemented", id="Produktkennung.", line="Versicherungssparte.", name="Produktname."),
            obj("Produktversion", "implemented", version="Versionskennung.", valid_from="Beginn der Tarifgültigkeit.",
                valid_until="Optionales Ende.", contents="Leistungsbausteine mit Beschreibung und gegebenenfalls Grenze.",
                premium_model="Schadenbedarfs- und Fixkostenstrang mit diskreten Faktoren.",
                acceptance_rules="Annahme- und Ablehnungsregeln einschließlich Vertragsgrenze.",
                termination_terms="Fristen für Storno und Widerruf.",
                change_pricing_rules="Entscheidung über Neuberechnung bei Änderungen.",
                tariff_change_rules="Versionen, in die ein Vertrag wechseln darf.",
                adjustment_rules="Höchstsatz und Fristen für Beitragsanpassungen im Bestand.",
                business_events="Vorgänge wie Kündigung mit Auslöser, Fristen, Voraussetzungen und Folgen."),
            obj("Tarifparameter", "implemented", postal_code="Postleitzahl.", age="Alter in Jahren.",
                family="Single oder Couple.", children="Anzahl der Kinder."),
        ],
        "restrictions": [
            rule("Kunde", "implemented", "Berechnet den Beitrag mit zulässigen Eingabewerten. Tarifversion und Regeln werden vom System bestimmt."),
            rule("Produktverantwortung", "proposed", "Neue Versionen mit Leistungen, Beitragsmodell, Annahmeregeln und Fristen vollständig pflegen."),
        ],
    },
    "offers": {
        "objects": [
            obj("Beratungsbedarf", "proposed", customer="Bezug zum Kunden.", requirements="Gewünschte Deckung und Bedarf."),
            obj("Angebot", "implemented", product_version="Gewählte Produktversion.", inputs="Tarifangaben.", premium="Festgehaltener Beitrag.",
                valid_until="Letzter Tag der Annahme.", status="Offen, angenommen oder abgelaufen.", application_id="Antrag aus dem Angebot."),
        ],
        "restrictions": [
            rule("Sachbearbeitung", "implemented", "Angebote nur für Angaben erstellen, die die Annahmeregeln der Produktversion erfüllen."),
            rule("Beratung", "proposed", "Beratungsbedarf dokumentieren."),
            rule("Kunde", "implemented", "Offene Angebote über ihren Link ansehen und genau einmal in einen Antrag überführen."),
        ],
    },
    "policies": {
        "objects": [
            obj("Antrag", "implemented", id="Antragskennung.", customer_id="Zugeordneter Kunde.",
                inputs="Tarifparameter.", quote="Gespeicherte Berechnung mit Produktversion.",
                status="Prüf- und Bearbeitungsstand.", effective_at="Gewünschter Beginn."),
            obj("Police", "implemented", id="Policenkennung.", customer_id="Erster Versicherungsnehmer, Wechsel stehen in den Vertragsänderungen.",
                status="Vertragszustand.", effective_at="Fachlicher Beginn.", effective_until="Zuletzt vereinbartes Ende, exklusiv.",
                cancelled_to="Wirksames Kündigungsdatum.",
                renews="Verlängerung zum vereinbarten Ende, sofern nicht gekündigt.",
                recorded_at="Zeitpunkt der Erfassung.", validity="Technische und fachliche Gültigkeitsintervalle."),
            obj("Vertragsänderung", "implemented", changes="Geänderte Vertragsmerkmale.", reason="Begründung.",
                effective_at="Wirksamkeitsdatum.", price_decision="Entscheidung über Beitragsneuberechnung."),
        ],
        "restrictions": [
            rule("Kunde", "implemented", "Bei Storno und Widerruf gelten produktbezogene Gründe und Fristen. Die Privathaftpflicht erlaubt keine zeitliche Überschneidung aktiver Verträge."),
            rule("Kunde", "implemented", "Tarifwechsel ab heute in zugelassene Versionen, nach einem Vergleich von Beitrag und Leistungen."),
            rule("Kunde", "implemented", "Sonderkündigung zum Anpassungstag innerhalb eines Monats nach der Mitteilung einer Beitragserhöhung."),
            rule("Sachbearbeitung", "implemented", "Beitragsanpassungen im Bestand benötigen eine Vorschau und die Freigabe durch eine zweite Person."),
            rule("Sachbearbeitung", "implemented", "Änderungen werden historisiert. Produktregeln bestimmen, ob ein neuer Beitrag berechnet wird."),
        ],
    },
    "claims": {
        "objects": [
            obj("Schaden", "implemented", number="Schadennummer.", customer_id="Kunde, dem der Schaden gehört.",
                channel="Meldung im Portal oder intern.", status="Abgeleiteter Bearbeitungsstand."),
            obj("Schadenangabe", "implemented", description="Unveränderte Angaben des Kunden zum Ereignis.", occurred_on="Gemeldeter Schadentag."),
            obj("Teilschaden", "implemented", position="Nummer innerhalb des Schadens.", damage_kind="Schadenart der Sparte.",
                claimant="Angaben zu Geschädigten.", estimated_amount="Geschätzte Höhe."),
            obj("Vertragszuordnung", "implemented", policy_id="Zugeordneter Vertrag.", effective_at="Festgestellter Schadentag.",
                reason="Begründung einer Änderung."),
            obj("Deckungsprüfung", "implemented", item_id="Geprüfter Teilschaden.", outcome="Versichert oder nicht versichert.",
                coverage_limit="Leistungsgrenze der Produktversion."),
            obj("Interne Notiz", "implemented", content="Text, für Kunden nicht sichtbar."),
            obj("Auswertung", "proposed", findings="Vorschläge aus den Angaben mit Textstelle.", analyzer="Verfahren und Version.",
                review="Übernahme, Berichtigung oder Ablehnung durch eine Person."),
            obj("Schadenreserve", "implemented", amount="Voraussichtlich noch zu zahlender Betrag.", basis="Schätzung, Entscheidung oder keine Leistung.",
                method="Verfahren, derzeit pauschal je Schadenart."),
            obj("Schadenprüfung", "implemented", recorded_by="Prüfende Person."),
            obj("Schadenentscheidung", "implemented", assessment_id="Deckungsprüfung, auf der sie beruht.",
                outcome="Leistung, Teilleistung, Ablehnung oder geschlossen.", amount="Betrag einer Leistung.", reason="Fachliche Begründung."),
            obj("Schadenzahlung", "implemented", recipient="Kunde oder geschädigte Person.", amount="Noch offener Betrag der Entscheidung.",
                state="Wartet auf Freigabe, gezahlt, abgelehnt oder überholt."),
        ],
        "restrictions": [
            rule("Schadenbearbeitung", "implemented", "Zahlungen gibt eine zweite Person frei, unabhängig vom Betrag."),
            rule("Kunde", "implemented", "Schäden zu eigenen Verträgen melden, ergänzen und ihren Stand einsehen."),
            rule("Schadenbearbeitung", "implemented", "Meldungen erfassen, Notizen schreiben und die Vertragszuordnung begründet ändern."),
            rule("Schadenbearbeitung", "implemented", "Nur die prüfende Person entscheidet, je Teilschaden und mit Begründung."),
            rule("Schadenbearbeitung", "implemented", "Keine Leistung ohne Versicherungsschutz am Schadentag oder über der Leistungsgrenze."),
        ],
    },
    "disputes": {
        "objects": [
            obj("Einspruch", "implemented", number="Fallnummer.", decision="Angefochtene Entscheidung mit ihrer Kennung.", received_on="Tag des Eingangs.",
                due_on="Letzter Tag für die Antwort.", assignee="Zuständige, unbeteiligte Person.", state="In Bearbeitung, wartet auf Kunden, zurückgenommen oder entschieden."),
            obj("Eintrag", "implemented", kind="Vorbringen, Rückfrage, Zwischenbescheid, Rücknahme, Zuständigkeit, Fristmeldung oder Antwort.", channel="Portal, Brief, E-Mail, Telefon oder Postfach."),
            obj("Bewertung", "implemented", result="Je Prüfpunkt erfüllt, nicht erfüllt oder offen.", evidence="Beleg.", sources="Fundstellen mit Wortlaut am Tag der Entscheidung.",
                prospects="Interne Einschätzung der Aussichten."),
            obj("Entscheidung über den Einspruch", "implemented", outcome="Abhilfe, teilweise Abhilfe, Zurückweisung oder Vergleich.", remedy="Ausgeführte Abhilfe.",
                content="Begründung für den Kunden."),
        ],
        "restrictions": [
            rule("Kunde", "implemented", "Einspruch gegen eigene Entscheidungen einlegen, ergänzen und zurücknehmen, ohne Frist und Form."),
            rule("Sachbearbeitung", "implemented", "Wer entschieden oder freigegeben hat, ist nicht für den Einspruch zuständig."),
            rule("Sachbearbeitung", "implemented", "Einsprüche gegen Kündigungen des Versicherers bearbeitet nur die Rolle legal."),
            rule("Sachbearbeitung", "implemented", "Entscheiden kann nur die zuständige Person auf ihrer eigenen, vollständigen Bewertung."),
        ],
    },
    "billing": {
        "objects": [
            obj("Rechnungsempfänger", "implemented", customer_id="Kunde, dem Rechnung, Zahlung oder Mahnung gehört."),
            obj("Zahlweise", "implemented", frequency="Jährlich, vierteljährlich oder monatlich.", surcharge_percent="Zuschlag laut Produktversion.",
                effective_at="Beginn des ersten betroffenen Versicherungsjahres."),
            obj("Rate", "implemented", invoice_id="Zugehörige Rechnung.", due_date="Fälligkeit.", amount="Fälliger Betrag."),
            obj("Lastschriftmandat", "implemented", reference="Mandatsreferenz.", account_holder="Kontoinhaber.",
                iban="IBAN, Ausgabe nur maskiert.", ended_at="Ende durch Ersatz oder Widerruf."),
            obj("Rechnung", "implemented", id="Rechnungskennung.", amount="Rechnungsbetrag einschließlich Steuer.",
                tax_rate="Steuersatz der Sparte.", tax_amount="Enthaltene Versicherungsteuer.",
                status="Offen, teilweise bezahlt, überfällig oder ausgeglichen.", open="Offener Betrag."),
            obj("Buchung", "implemented", kind="Eingang, Auszahlung, Rücklastschrift oder Korrektur.",
                amount="Betrag.", effective_at="Buchungsdatum.", invoice_id="Optional angegebene Rechnung."),
            obj("Mahnverfahren", "implemented", items="Überfällige Forderungen.", stage="Erreichte Mahnstufe.",
                deadline="Zahlungsfrist.", hold="Mahnsperre mit Begründung."),
        ],
        "restrictions": [
            rule("Abrechnung", "implemented", "Zahlungen erfassen und Guthaben auszahlen. Korrekturen sind begründete Gegenbuchungen."),
            rule("Kunde", "implemented", "Eigene Rechnungen und Zahlungsstände einsehen, Zahlweise und Mandat eigener Verträge ändern."),
        ],
    },
    "documents": {
        "objects": [
            obj("Dokument", "implemented", id="Dokumentkennung.", reference="Vertrag, Rechnung oder Schaden.",
                type="Dokumentart.", created_at="Erstellungszeitpunkt."),
            obj("Versandauftrag", "implemented", document_id="Zugehöriges Dokument.", channel="Kundenportal oder Post.",
                state="Steht aus, ruht, fehlgeschlagen, zugestellt oder geschlossen."),
            obj("Schreiben", "proposed", template="Vorlagenversion.", recipient="Empfängerbezug.",
                status="Erstellungsstand."),
        ],
        "restrictions": [
            rule("Sachbearbeitung", "proposed", "Dokumente dem fachlich passenden Vorgang zuordnen."),
            rule("Kunde", "implemented", "Eigene Dokumente einsehen und als PDF abrufen, interne Schreiben ausgenommen."),
        ],
    },
    "access": {
        "objects": [
            obj("Rolle", "proposed", name="Fachliche Rolle, etwa Sachbearbeitung.", scope="Zuständiger Arbeitsbereich."),
            obj("Freigabeentscheidung", "proposed", subject="Betroffener Vorgang.", outcome="Fachliche Entscheidung.",
                recorded_at="Zeitpunkt der Entscheidung."),
        ],
        "restrictions": [
            rule("Fachverantwortung", "proposed", "Fachliche Zuständigkeiten und notwendige Freigaben festlegen."),
        ],
    },
    "analytics": {
        "objects": [
            obj("Kennzahl", "proposed", definition="Berechnungsdefinition.", period="Berichtszeitraum.",
                value="Ermittelter Wert."),
            obj("Auswertung", "proposed", filters="Fachlicher Ausschnitt.", generated_at="Erstellungszeitpunkt."),
        ],
        "restrictions": [
            rule("Fachsteuerung", "proposed", "Kennzahlen für den vereinbarten Bereich und Zeitraum auswerten."),
        ],
    },
    "law-compliance-reporting": {
        "objects": [
            obj("Prüfung", "implemented", ruleset="Kennung des verwendeten Regelwerks.",
                findings="Ergebnisse der regelbasierten Beispielprüfung.", outcome="Prüfergebnis."),
            obj("Rechtsakt", "implemented", reference="Kennung beim Anbieter.", binding="Stufe der Verbindlichkeit.",
                version="Fassung mit Gültigkeit und Abrufzeit."),
            obj("Vorschrift", "implemented", label="Paragraph, Artikel oder Anhang.", text="Wortlaut je Fassung."),
            obj("Urteil und Aufsichtsposition", "proposed", reference="Fundstelle.", classification="Eigene Einordnung, getrennt vom Wortlaut."),
            obj("Quartalsbericht", "implemented", quarter="Berichtszeitraum, zum Beispiel 2026-Q4.", version="Fassung mit Kenntnisstand, Regelversion und Prüfsumme.",
                figures="Kennzahlen je Sparte mit Vorquartal.", open_points="Lücken und nicht bestandene Prüfungen.", outcome="Freigabe oder Rückgabe durch die Geschäftsleitung."),
        ],
        "restrictions": [
            rule("Compliance", "implemented", "Die lokale Beispielprüfung liefert regelbasierte Hinweise zur fachlichen Bewertung."),
            rule("Quartalsbericht", "implemented", "Nur die Rolle management gibt einen Bericht frei oder zurück. Er wird an keine Behörde übermittelt."),
            rule("Fachverantwortung", "proposed", "Rechtliche Bewertungen fachlich prüfen und Freigaben dokumentieren."),
        ],
    },
    "ai": {
        "objects": [
            obj("Modellanfrage", "implemented", application="Anfragende Anwendung mit Datenklasse.", path="Weg zum Modell und Entscheidung der Zugangsregel.",
                effort="Tokens, Dauer und Kosten, ohne Texte."),
            obj("Vorschlag", "proposed", task="Fachliche Aufgabe.", content="Erzeugter Vorschlag.",
                sources="Bezugsinformationen.", review="Ergebnis menschlicher Prüfung."),
        ],
        "restrictions": [
            rule("Modellzugang", "implemented", "Kundendaten gehen nur an einen eigenen Modellserver, Gesundheitsdaten an kein Modell. Ohne eingeschalteten Schalter geht keine Anfrage hinaus."),
            rule("Fachbearbeitung", "proposed", "Vorschläge prüfen und fachliche Entscheidungen selbst verantworten."),
        ],
    },
}
