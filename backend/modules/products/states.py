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
    Subject("offer", "Angebot", (
        State("none", "Kein Angebot", "Zu diesen Angaben ist noch kein Angebot gespeichert."),
        State("open", "Offen", "Angebot ist gültig und noch nicht angenommen."),
        State("accepted", "Angenommen", "Zum Angebot liegt ein Antrag vor."),
    ), "Ein offenes Angebot läuft mit seinem letzten Gültigkeitstag ab. Dafür ist kein Vorgang nötig. "
       "Ein Löschlauf entfernt später die Angaben zur Person."),
    Subject("application", "Antrag", (
        State("none", "Nicht gestellt", "Es liegt noch kein Antrag vor."),
        State("unassigned", "Ohne Kunde", "Altantrag aus der Zeit vor der Kundenzuordnung."),
        State("submitted", "Eingereicht", "Der automatische Abschluss ist angehalten, der Antrag wartet auf die Prüfung."),
        State("identity_review", "Identität offen", "Ähnliche Kunden sind vorhanden, ein Nachweis steht aus."),
        State("start_confirmation", "Beginn offen", "Angenommen, der Kunde muss den Beginn noch bestätigen."),
        State("expired", "Beendet", "Nachweis oder Bestätigung fehlt nach Ablauf der Frist."),
        State("accepted", "Angenommen", "Annahmeregeln und Vertragsgrenze sind erfüllt."),
        State("rejected", "Abgelehnt", "Annahmeregeln oder Vertragsgrenze sind nicht erfüllt."),
        State("issued", "Policiert", "Zum Antrag besteht ein Vertrag."),
        State("revoked", "Widerrufen", "Der Kunde hat den Antrag fristgerecht widerrufen."),
    )),
    Subject("application_information", "Unterlagen zum Antrag", (
        State("none", "Nicht erstellt", "Der Kunde hat noch keine Unterlagen erhalten."),
        State("provided", "Bereitgestellt", "Bedingungen, Informationen und Widerrufsbelehrung sind festgehalten."),
        State("used", "Bestätigt", "Der Kunde hat mit ihnen einen Antrag gestellt."),
    ), "Unterlagen ohne Antrag entfernt ein Löschlauf nach 90 Tagen."),
    Subject("application_inquiry", "Anfrage zum Antrag", (
        State("none", "Keine Anfrage", "Der Antrag wartet nicht auf den Kunden."),
        State("open", "Offen", "Der Kunde hat 14 Tage Zeit für Nachweis oder Bestätigung."),
        State("proven", "Bestätigt", "Code oder Anmeldung im Portal haben genügt."),
        State("expired", "Abgelaufen", "Es ging keine Bestätigung ein."),
        State("obsolete", "Erledigt", "Der Antrag ist auf anderem Weg entschieden."),
    ), "Betrifft die Identität oder den Beginn. Je Antrag ist höchstens eine Anfrage offen."),
    Subject("withdrawal", "Widerrufserklärung", (
        State("none", "Nicht erklärt", "Es liegt keine Erklärung vor."),
        State("pending", "Prüfung steht aus", "Eingang ist bestätigt, die Prüfung scheiterte und wird im Tageslauf wiederholt."),
        State("unmatched", "Nicht zugeordnet", "Name und Nummer passen zu keinem Antrag oder Vertrag. Die Angaben sind 14 Tage lang berichtigbar."),
        State("accepted", "Wirksam", "Antrag oder Vertrag ist widerrufen."),
        State("rejected", "Unwirksam", "Frist abgelaufen oder Vertrag übergegangen. Der Kunde erhält ein Schreiben mit dem Grund."),
        State("repeated", "Bereits widerrufen", "Ein früherer Widerruf hatte schon Erfolg. Es entsteht keine zweite Buchung."),
    ), "Der erste Eingang bleibt maßgeblich, auch wenn Angaben später berichtigt werden."),
    Subject("contract", "Vertrag", (
        State("none", "Kein Vertrag", "Zum Antrag ist noch kein Vertrag angelegt."),
        State("active", "Aktiv", "Vertrag läuft, kein Ende durch Kündigung, Todesfall oder abgelehnte Verlängerung erfasst."),
        State("expiring", "Läuft aus", "Eine frühere Regel hat die Verlängerung abgelehnt, der Vertrag endet zum vereinbarten Tag. Heute muss eine Person rechtzeitig kündigen."),
        State("cancelled_customer", "Vom Kunden gekündigt", "Vertragsende durch den Kunden erfasst, auch wenn es noch bevorsteht."),
        State("cancelled_insurer", "Vom Versicherer gekündigt", "Vertragsende durch den Versicherer erfasst, auch wenn es noch bevorsteht."),
        State("ended_death", "Durch Todesfall beendet", "Vertrag endet mit Ablauf des Todestags."),
        State("revoked", "Widerrufen", "Vertrag ist mit dem Widerruf aufgehoben, ohne Schaden ab Beginn."),
    )),
    Subject("payment_frequency", "Zahlweise", (
        State("none", "Nicht vereinbart", "Es besteht noch kein Vertrag."),
        State("yearly", "Jährlich", "Eine Rate je Versicherungsjahr."),
        State("quarterly", "Vierteljährlich", "Vier Raten je Versicherungsjahr."),
        State("monthly", "Monatlich", "Zwölf Raten je Versicherungsjahr."),
    )),
    Subject("mandate", "Lastschriftmandat", (
        State("none", "Kein Mandat", "Der Kunde hat für diesen Vertrag noch kein Mandat erteilt."),
        State("active", "Gültig", "Mandat ist erteilt und verwendbar."),
        State("suspended", "Ruht", "Mandat wird wegen einer Todesfallmeldung nicht verwendet."),
        State("ended", "Beendet", "Mandat ist widerrufen oder endete mit dem Wechsel des Versicherungsnehmers."),
    )),
    Subject("dunning", "Mahnungen", (
        State("enabled", "Möglich", "Überfällige Rechnungen werden gemahnt."),
        State("paused", "Angehalten", "Mahnungen gegen den Kunden ruhen wegen einer Todesfallmeldung."),
    ), "Mahnstufen und die Mahnsperre eines Vertrags stehen als eigene Gegenstände."),
    Subject("portal_access", "Portalzugang", (
        State("open", "Offen", "Der Kunde kann das Kundenportal nutzen."),
        State("locked", "Gesperrt", "Der Zugang ist wegen einer Todesfallmeldung, einer eingeschränkten Verarbeitung oder nach der Löschung gesperrt."),
    ), "Der Zugang öffnet erst wieder, wenn kein Sperrgrund mehr besteht."),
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
        State("rejected", "Abgelehnt", "Eine Person hat den Vorschlag mit Begründung abgelehnt."),
        State("outdated", "Überholt", "Die Entscheidung hinter dem Vorschlag gilt nicht mehr."),
    )),
    Subject("premium_calculation", "Beitragsberechnung", (
        State("none", "Nicht berechnet", "Zu diesen Angaben gibt es noch keine Berechnung."),
        State("stored", "Gespeichert", "Eingaben, Produktversion und Ergebnis sind festgehalten."),
    ), "Berechnungen zu Angeboten, Anträgen und Verträgen speichern die jeweiligen Vorgänge selbst."),
    Subject("customer_record", "Kundendatensatz", (
        State("none", "Nicht angelegt", "Die Person ist noch nicht als Kunde erfasst."),
        State("active", "Geführt", "Datensatz ist änderbar und kann Verträge halten."),
        State("deceased", "Todesfall gemeldet", "Änderungen sind gesperrt, bis die Meldung zurückgenommen wird."),
        State("merged", "Zusammengeführt", "Es gilt der Zielkunde. Der Datensatz bleibt erhalten."),
        State("erased", "Gelöscht", "Angaben zur Person sind entfernt, Kennungen bleiben."),
    )),
    Subject("processing", "Verarbeitung der Kundendaten", (
        State("open", "Uneingeschränkt", "Vorgänge zum Kunden sind möglich."),
        State("restricted", "Eingeschränkt", "Änderungen und Portalzugang sind gesperrt."),
    )),
    Subject("erasure_hold", "Löschsperre", (
        State("none", "Keine Sperre", "Fällige Daten dürfen gelöscht werden."),
        State("active", "Gesperrt", "Zu diesem Kunden wird nichts gelöscht."),
    )),
    Subject("erasure_run", "Löschlauf", (
        State("none", "Keine Vorschau", "Es liegt keine Vorschau vor."),
        State("pending", "Wartet auf Freigabe", "Vorschau ist gespeichert, gelöscht ist noch nichts."),
        State("approved", "Freigegeben", "Einträge werden einzeln erneut geprüft und gelöscht."),
        State("rejected", "Verworfen", "Die Vorschau wurde mit Begründung abgelehnt."),
        State("outdated", "Überholt", "Es gibt eine neuere Vorschau."),
    )),
    Subject("invoice", "Rechnung", (
        State("none", "Nicht erstellt", "Der Zeitraum ist noch nicht berechnet."),
        State("open", "Offen", "Der Betrag ist noch nicht vollständig bezahlt."),
        State("settled", "Ausgeglichen", "Es ist nichts mehr offen."),
    ), "Nachbelastungen und Gutschriften entstehen als Folge „Beitrag taggenau ausgleichen“ anderer Vorgänge. "
       "Auch eine Gutschrift kann eine Rechnung ausgleichen."),
    Subject("payment", "Buchung", (
        State("none", "Nicht erfasst", "Es gibt noch keine Buchung."),
        State("booked", "Gebucht", "Zahlung oder Auszahlung ist im Vertragskonto erfasst."),
        State("reversed", "Zurückgebucht", "Eine Gegenbuchung hebt die Buchung auf."),
    )),
    Subject("refund", "Auszahlung eines Guthabens", (
        State("none", "Nicht beauftragt", "Es gibt nichts auszuzahlen."),
        State("account_missing", "Konto fehlt", "Der Kunde muss im Portal ein Konto nennen."),
        State("ordered", "Beauftragt", "Der nächste Tageslauf zahlt das Guthaben aus."),
        State("paid", "Ausgezahlt", "Das Guthaben ist gebucht und ausgezahlt."),
        State("settled", "Ohne Auszahlung erledigt", "Bis zur Auszahlung bestand kein Guthaben mehr."),
    ), "Endet das Mandat vor der Auszahlung oder kommt eine Zahlung zurück, fehlt wieder ein Konto."),
    Subject("bank_entry", "Umsatz im Kontoauszug", (
        State("none", "Nicht eingelesen", "Kein eingelesener Auszug nennt den Umsatz."),
        State("open", "Eingelesen", "Die Regel hat ihn noch nicht ausgewertet. Solange ruhen alle Mahnungen."),
        State("unclear", "Unklar", "Eine Person ordnet ihn zu. Mögliche Zahler werden so lange nicht gemahnt."),
        State("assigned", "Zugeordnet", "Er gehört zu einer Buchung, einem Schaden oder einem Zahlungsauftrag."),
        State("returned", "Zurücküberwiesen", "Der Betrag geht an den Absender zurück."),
        State("explained", "Erklärt", "Eine Person hat begründet, warum er zu keinem Vertrag gehört."),
    )),
    Subject("bank_deviation", "Abweichung zwischen Bank und Buchung", (
        State("none", "Keine", "Bank und Buchung stimmen überein."),
        State("open", "Offen", "Eine Zahlung fehlt auf einer Seite oder Auszüge schließen nicht aneinander an."),
        State("explained", "Erklärt", "Eine Person hat die Abweichung begründet."),
    ), "Kommt der fehlende Umsatz später, entfällt die Abweichung von selbst."),
    Subject("sanctions_list", "Sanktionsliste", (
        State("outdated", "Nicht von heute", "Ohne Abruf von heute verlässt keine Zahlung das System."),
        State("current", "Von heute", "Der letzte Abruf ist von heute."),
    )),
    Subject("sanctions_hit", "Möglicher Sanktionstreffer", (
        State("none", "Kein Treffer", "Kein Name stimmt überein."),
        State("open", "Offen", "Zahlungen an diese Person sind angehalten, eine Person klärt den Treffer am selben Tag."),
        State("excluded", "Ausgeschlossen", "Gemeint ist eine andere Person. Der Ausschluss gilt, solange Name und Listeneintrag gleich bleiben."),
        State("confirmed", "Bestätigt", "Es ist die gelistete Person. Zahlungen bleiben angehalten."),
        State("reported", "Gemeldet", "Die Meldung an die Behörde ist eingetragen."),
    )),
    Subject("dunning_case", "Mahnverfahren", (
        State("none", "Kein Verfahren", "Die Forderung ist nicht gemahnt."),
        State("first_notice", "Erste Mahnung", "Erste Zahlungsfrist läuft oder ist abgelaufen."),
        State("second_notice", "Letzte Mahnung", "Nach Ablauf dieser Frist ist eine Kündigung möglich."),
        State("ended", "Beendet", "Die gemahnten Forderungen sind ausgeglichen."),
    ), "Auch eine Gutschrift aus einer Vertragsänderung beendet ein ausgeglichenes Verfahren."),
    Subject("dunning_hold", "Mahnsperre", (
        State("none", "Keine Sperre", "Fällige Mahnungen entstehen."),
        State("active", "Gesperrt", "Für den Vertrag entsteht keine Mahnung."),
    ), "Eine befristete Sperre endet auch ohne Vorgang mit ihrem letzten Tag."),
    Subject("termination_proposal", "Kündigungsvorschlag", (
        State("none", "Kein Vorschlag", "Kein Mahnverfahren ist abgeschlossen, und nichts spricht gegen die Verlängerung."),
        State("open", "Offen", "Eine Person muss entscheiden. Ohne Entscheidung besteht der Vertrag fort."),
        State("approved", "Umgesetzt", "Der Versicherer hat gekündigt."),
        State("rejected", "Abgelehnt", "Für dasselbe Mahnverfahren oder Vertragsende entsteht kein neuer Vorschlag."),
    )),
    Subject("disclosure_case", "Fall zu falschen Angaben oder Gefahrerhöhung", (
        State("none", "Kein Fall", "Es ist kein Umstand bekannt, der den Vertrag ändert."),
        State("hearing", "Anhörung läuft", "Der Kunde kann Stellung nehmen. Vorher entscheidet niemand."),
        State("decision", "Entscheidung offen", "Der Kunde hat geantwortet oder die Zeit dafür ist vorbei. Eine Person bewertet das Verschulden."),
        State("signature", "Schreiben zu unterschreiben", "Die Entscheidung wirkt erst mit dem unterschriebenen Schreiben."),
        State("closed", "Abgeschlossen", "Das Ergebnis steht fest. Ohne Erklärung bis zum letzten Tag bleibt der Vertrag unverändert."),
    )),
    Subject("receipt", "Zugang der letzten Mahnung", (
        State("none", "Nicht nachgewiesen", "Ohne Nachweis folgt aus der Mahnung keine Kündigung."),
        State("proven", "Nachgewiesen", "Der Kunde hat das Schreiben geöffnet, oder die Post hat die Zustellung gemeldet."),
    )),
    Subject("adjustment_run", "Beitragsanpassung", (
        State("none", "Keine Vorschau", "Für den Tarif ist keine Anpassung vorbereitet."),
        State("pending", "Wartet auf Freigabe", "Bestand und erwartete Beiträge sind festgehalten. Zwei Personen der Geschäftsleitung müssen zustimmen."),
        State("approved", "Freigegeben", "Der Tageslauf setzt die Anpassung je Vertrag um."),
        State("rejected", "Verworfen", "Kein Vertrag wird geändert."),
    )),
    Subject("delivery", "Dokumentenversand", (
        State("pending", "Versand steht aus", "Der nächste Tageslauf unternimmt einen Versuch."),
        State("held", "Ruht", "Der Empfänger ist gesperrt, es wird nichts versendet."),
        State("failed", "Fehlgeschlagen", "Drei Versuche sind gescheitert, eine Person muss klären."),
        State("delivered", "Zugestellt", "Dokument steht im Portal oder ging per Post heraus."),
        State("closed", "Geschlossen", "Der Auftrag endete ohne Zustellung."),
    ), "Jedes neue Dokument erhält einen Versandauftrag. Er ruht, solange der Empfänger gesperrt ist."),
    Subject("mail_hints", "Hinweise per E-Mail", (
        State("on", "Angeschaltet", "Der Kunde erhält eine E-Mail, wenn neue Post im Portal liegt."),
        State("off", "Abgeschaltet", "Es geht keine E-Mail hinaus. Wichtige Schreiben gehen per Post."),
    ), "Voreingestellt sind Hinweise an. Ohne Portalzugang entsteht keine E-Mail."),
    Subject("instant_decision", "Sofortbearbeitung durch KI", (
        State("off", "Keine Einwilligung", "Eine Person entscheidet über Schäden. Das ist die Voreinstellung."),
        State("on", "Eingewilligt", "Der Kunde hat eingewilligt. Bis es die Sofortbearbeitung gibt, entscheidet weiter eine Person."),
    ), "Es gibt sie als allgemeine Einstellung des Kunden und je Schaden. Eine neue Fassung des Hinweistextes beendet frühere Einwilligungen."),
    Subject("mail_address", "E-Mail-Adresse", (
        State("unconfirmed", "Nicht bestätigt", "Hinweise gehen an die Adresse, wichtige Schreiben trotzdem per Post."),
        State("confirmed", "Bestätigt", "Der Kunde hat den Code aus der E-Mail im Portal eingegeben. Wichtige Schreiben gehen mit Hinweis ins Portal."),
        State("undeliverable", "Unzustellbar", "Eine E-Mail kam zurück. Es gehen keine Hinweise mehr hinaus."),
    ), "Der Stand gilt für genau eine Adresse. Eine geänderte Adresse beginnt unbestätigt."),
    Subject("mail_notice", "E-Mail-Hinweis", (
        State("none", "Kein Hinweis", "Es liegt nichts Neues im Portal, oder ein früherer Hinweis deckt es ab."),
        State("sent", "Übergeben", "Der Versandweg hat die E-Mail angenommen."),
        State("failed", "Fehlgeschlagen", "Der Versandweg hat einen Fehler gemeldet."),
    ), "Eine E-Mail ist ein Hinweis und kein Nachweis, dass ein Schreiben zugegangen ist."),
    Subject("contract_event", "Vertragsereignis", (
        State("pending", "Nicht ausgewertet", "Das Ereignis wartet auf den Tageslauf."),
        State("completed", "Erledigt", "Alle erwarteten Dokumente sind entstanden."),
        State("review", "In der Prüfliste", "Eine Person muss den Fall prüfen."),
        State("closed", "Geprüft", "Der Eintrag ist mit Begründung abgeschlossen."),
    ), "Ereignisse entstehen mit jeder Bewegung eines Vertrags."),
    Subject("personnel_record", "Stand der Personaldatei", (
        State("none", "Nicht erfasst", "Zur Personalnummer ist nichts gespeichert."),
        State("stored", "Gespeichert", "Erster Tag und Austrittstag sind bekannt. Neue Stände kommen hinzu."),
    ), "Der neueste Stand je Personalnummer gilt."),
    Subject("account_right", "Besonderes Recht eines Kontos", (
        State("none", "Nicht vergeben", "Das Konto hatte das Recht nie."),
        State("requested", "Beantragt", "Eine zweite Person muss freigeben. Eine laufende Freigabe gilt bis zum Ablauf weiter."),
        State("granted", "Freigegeben", "Gilt 365 Tage, danach wirkt das Recht nicht mehr."),
        State("revoked", "Entzogen", "Das Konto hat die Rolle nicht mehr."),
    ), "Der Ablauf ergibt sich aus dem Datum der Freigabe."),
    Subject("account", "Konto", (
        State("none", "Kein Konto", "Es gibt kein Konto mit diesem Namen."),
        State("start_password", "Startpasswort", "Vor der Nutzung ist ein eigenes Passwort nötig."),
        State("active", "Aktiv", "Das Konto kann seine Bereiche nutzen."),
        State("disabled", "Gesperrt", "Eine Anmeldung ist nicht möglich."),
    )),
    Subject("session", "Sitzung", (
        State("none", "Keine Sitzung", "Niemand ist mit diesem Zugang angemeldet."),
        State("pending", "Zweiter Faktor fehlt", "Das Passwort stimmt. Mitarbeitende müssen binnen 15 Minuten den zweiten Faktor nachweisen."),
        State("active", "Angemeldet", "Die Sitzung gilt höchstens acht Stunden."),
        State("ended", "Beendet", "Das Sitzungstoken gilt nicht mehr."),
    ), "Eine Sitzung endet auch ohne Vorgang nach acht Stunden. Fünf Fehlversuche sperren die Anmeldung für 15 Minuten."),
    Subject("second_factor", "Zweiter Faktor eines Mitarbeiterkontos", (
        State("none", "Nicht eingerichtet", "Bei der nächsten Anmeldung ist eine Authenticator-App einzurichten."),
        State("active", "Eingerichtet", "Jede Anmeldung verlangt einen Code aus der App."),
        State("requested", "Zurücksetzen beantragt", "Bei besonderen Rechten muss ein zweiter Admin freigeben. Bis dahin gilt die App weiter."),
    )),
    Subject("portal_code", "Code zum Kundenportal", (
        State("none", "Kein Code", "Es wurde noch kein Code versendet."),
        State("open", "Gültig", "Der Code gilt 30 Tage und nur für seinen Vertrag."),
        State("redeemed", "Eingelöst", "Mit dem Code wurde ein Zugang eingerichtet oder ein Vertrag zugeordnet."),
        State("replaced", "Ersetzt", "Ein neuerer Code gilt."),
        State("locked", "Gesperrt", "Fünf Fehlversuche haben den Code beendet."),
        State("expired", "Abgelaufen", "Der Code wurde nicht rechtzeitig genutzt."),
    ), "Lässt sich ein Vertrag trotz richtigem Code nicht zuordnen, bleibt der Code gültig."),
    Subject("portal_confirmation", "Zweiter Faktor im Kundenportal", (
        State("none", "Kein Code", "Für diese Sitzung wurde kein Code angefordert."),
        State("open", "Gültig", "Der Code gilt per E-Mail 10 Minuten für eine Sitzung, per Brief 14 Tage."),
        State("replaced", "Ersetzt", "Ein neuerer Code auf demselben Weg gilt."),
        State("confirmed", "Bestätigt", "Die Sitzung darf 15 Minuten lang Daten abrufen und Kontaktweg oder Bankverbindung ändern."),
        State("locked", "Gesperrt", "Fünf Fehlversuche haben den Code beendet."),
    ), "Code und Bestätigung enden auch ohne Vorgang mit ihrer Frist, die Bestätigung außerdem mit der Sitzung."),
    Subject("conversation", "Anliegen im Postfach", (
        State("none", "Kein Anliegen", "Es gibt noch keine Nachricht."),
        State("waiting", "Wartet auf Antwort", "Der Kunde hat geschrieben oder eine Datei gesendet. Es läuft eine Frist."),
        State("replied", "Beantwortet", "Die letzte Nachricht kam vom Versicherer."),
        State("closed", "Abgeschlossen", "Mit Begründung ohne Nachricht im Portal abgeschlossen."),
    ), "Zuständige Person, Frist und Lesestand gehören zum Anliegen und ändern seinen Zustand nicht."),
    Subject("dispute", "Einspruch oder Beschwerde", (
        State("none", "Kein Einspruch", "Gegen diese Entscheidung ist nichts offen."),
        State("open", "In Bearbeitung", "Der Eingang ist bestätigt, die Antwortfrist läuft. Bestrittene Beträge werden nicht gemahnt, die Daten nicht gelöscht."),
        State("waiting", "Wartet auf Kunden", "Es gibt eine Rückfrage. Frist und Schutz laufen weiter."),
        State("withdrawn", "Zurückgenommen", "Der Kunde hat den Einspruch beendet. Ein neuer ist möglich."),
        State("granted", "Abgeholfen", "Der Versicherer gibt dem Kunden recht und hat die Folge ausgeführt."),
        State("partly_granted", "Teilweise abgeholfen", "Der Versicherer gibt teilweise nach und hat die Folge ausgeführt."),
        State("rejected", "Zurückgewiesen", "Der Versicherer bleibt nach Prüfung bei seiner Entscheidung."),
        State("settled", "Verglichen", "Kunde und Versicherer haben sich geeinigt, die Folge ist ausgeführt."),
    ), "Zu einer Entscheidung ist höchstens ein Einspruch offen. Nach seinem Ende ist mit neuen Tatsachen ein weiterer möglich."),
    Subject("proceeding", "Verfahren außerhalb des Hauses", (
        State("none", "Kein Verfahren", "Es gibt kein Verfahren dieser Art und Instanz."),
        State("running", "Läuft", "Schlichtung, Aufsicht oder Gericht prüft. Bestrittene Beträge werden nicht gemahnt, die Daten nicht gelöscht. Bei einer Klage gegen den Kunden bleibt der Schaden offen."),
        State("decided", "Entscheidung liegt vor", "Das Ergebnis ist gespeichert, aber noch nicht wirksam. Nach einem Widerspruch gegen einen Mahnbescheid ist noch keine Klage erhoben."),
        State("effective", "Umsetzung nötig", "Das Ergebnis wirkt und ist noch umzusetzen."),
        State("provisional", "Vorläufig umgesetzt", "Ein vorläufig vollstreckbares Urteil ist umgesetzt, die Rechtskraft steht aus."),
        State("ended", "Beendet", "Das Verfahren ist abgeschlossen oder in der nächsten Instanz."),
    ), "Ein Verfahren gegen den Versicherer gehört zu einem Einspruch und schützt den Kunden auch nach dessen Ende. Eine Klage gegen den Kunden gehört zum Schaden, eine Klage des Versicherers zu einer Forderungssache. Eine weitere Instanz ist ein eigenes Verfahren."),
    Subject("recovery", "Forderungssache", (
        State("none", "Keine Forderungssache", "Die Forderung wird nicht gerichtlich geltend gemacht."),
        State("open", "Wartet auf Freigabe", "Der Vorschlag braucht eine zweite Person."),
        State("approved", "Freigegeben", "Mahnbescheid oder Klage darf eingereicht werden."),
        State("filed", "Eingereicht", "Ein eigenes Verfahren läuft."),
        State("completed", "Beendet", "Das eigene Verfahren ist abgeschlossen oder in eine Klage übergegangen."),
        State("rejected", "Abgelehnt", "Die zweite Person hat nicht freigegeben. Ein neuer Vorschlag ist möglich."),
        State("withdrawn", "Zurückgezogen", "Der Vorschlag gilt nicht mehr. Ein neuer ist möglich."),
        State("lapsed", "Verfallen", "Die Forderung wurde vor der Einreichung ausgeglichen."),
    ), "Offene Beiträge oder Rückforderungen eines Kunden zu einem Vertrag oder Schaden, die der Versicherer gerichtlich geltend machen will."),
    Subject("proceeding_deadline", "Frist in einem Verfahren", (
        State("none", "Keine Frist", "Es ist keine Frist eingetragen."),
        State("unconfirmed", "Nicht bestätigt", "Eine Person hat das Datum eingetragen, die zweite fehlt."),
        State("confirmed", "Bestätigt", "Zwei Personen haben dasselbe Datum eingegeben."),
        State("missed", "Versäumt", "Der Tag ist ohne Nachweis verstrichen. Der Eintrag bleibt auch nach der Klärung sichtbar."),
        State("completed", "Erledigt", "Mit Nachweis erledigt."),
        State("cancelled", "Aufgehoben", "Falsch eingetragen oder überholt, mit Grund."),
    )),
    Subject("attachment", "Datei", (
        State("none", "Keine Datei", "Es wurde nichts hochgeladen."),
        State("pending", "Wird geprüft", "Die Datei ist gespeichert und lässt sich noch nicht öffnen."),
        State("released", "Geprüft", "Die Datei lässt sich herunterladen."),
        State("blocked", "Nicht angenommen", "Die Prüfung hat die Datei beanstandet, ihr Inhalt ist entfernt."),
    ), "Ein Löschlauf entfernt später Namen und Inhalt."),
    Subject("small_claim", "Regel für kleine Schäden", (
        State("none", "Kein Ergebnis", "Der Kunde hat keine Forderung bestätigt, oder die Regel hat noch nicht geprüft."),
        State("eligible", "Könnte zugesagt werden", "Die Regel rechnet nur mit. Über den Schaden entscheidet eine Person."),
        State("person", "Eine Person entscheidet", "Mindestens eine Bedingung fehlt. Die Gründe sind gespeichert."),
        State("granted", "Zugesagt und gezahlt", "Die Regel hat die volle Forderung zugesagt und gezahlt."),
    ), "Die Regel lehnt nie ab und kürzt nie."),
    Subject("claim_hint", "Auffälligkeit zu einem Schaden", (
        State("none", "Kein Hinweis", "Keine der festgelegten Tatsachen trifft zu, oder der Hinweis ist gelöscht."),
        State("open", "Nicht geprüft", "Eine Tatsache stimmt mit einem anderen Schaden überein. Deshalb entscheidet eine Person."),
        State("confirmed", "Trifft zu", "Die prüfende Person hat den Hinweis bestätigt. Daraus folgt nichts von selbst."),
        State("dismissed", "Harmlos", "Die prüfende Person hat eine unverfängliche Erklärung festgehalten."),
    ), "Ein Hinweis führt zu einer Person, nie zu einer Ablehnung."),
    Subject("hint_fact", "Tatsache, nach der die Regel Auffälligkeiten sucht", (
        State("on", "Eingeschaltet", "Der Tageslauf sucht danach in allen Schäden mit offener Entscheidung."),
        State("off", "Abgeschaltet", "Die Regel sucht nicht mehr danach. Vorhandene Hinweise bleiben bis zu ihrer Frist."),
    ), "Ab- und einschalten kann nur die Geschäftsleitung."),
    Subject("claim_party", "Weiterer Beteiligter an einem Schaden", (
        State("none", "Nicht erfasst", "Die Akte nennt diesen Beteiligten nicht."),
        State("known", "Erfasst", "Art, Name, Beziehung zum Kunden und Beobachtungen sind gespeichert."),
    )),
    Subject("recourse", "Rückgriff bei einem Dritten", (
        State("none", "Kein Rückgriff", "Gegen diesen Beteiligten besteht kein Fall."),
        State("open", "Zu prüfen", "Ein Anspruch ist möglich. Eine sachkundige Person prüft die Haftung."),
        State("demanded", "Gefordert", "Der Dritte hat eine Frist für die Zahlung."),
        State("disputed", "Bestritten", "Der Dritte sieht es anders. Eine Person prüft und ändert, beendet oder klagt."),
        State("settled", "Erledigt", "Der geforderte Betrag ist gezahlt oder erlassen."),
        State("dropped", "Nicht weiterverfolgt", "Eine Person oder die Regel hat den Fall ohne weitere Forderung beendet."),
    ), "Wer mit dem Kunden zusammenlebt oder mitversichert ist, wird nie in Anspruch genommen."),
    Subject("claim_analysis", "Auswertung eines Schadens", (
        State("none", "Keine Auswertung", "Die Angaben sind nicht automatisch ausgewertet."),
        State("waiting", "Vorgemerkt", "Eine Person hat die Auswertung gestartet, das Ergebnis steht aus."),
        State("proposed", "Vorgeschlagen", "Vorschläge liegen der Sachbearbeitung vor."),
        State("reviewed", "Geprüft", "Eine Person hat jeden Vorschlag übernommen, berichtigt oder verworfen."),
        State("failed", "Ohne Vorschlag", "Störung oder keine verwertbare Antwort. Der Schaden ist unverändert."),
    ), "Ein Lauf je Eingabe, Regelversion und Modell. Er ändert nichts am Schaden."),
    Subject("reading", "Lesen von Post mit KI", (
        State("none", "Kein Lauf", "Keine KI hat den Text gelesen."),
        State("waiting", "Vorgemerkt", "Eine Person hat den Lauf gestartet, das Ergebnis steht aus."),
        State("completed", "Gelesen", "Hinweise oder Vorschläge liegen vor."),
        State("failed", "Ohne Ergebnis", "Störung, keine verwertbare Antwort oder der Text war schon bearbeitet."),
    ), "Ein Lauf je Eingabe, Regelversion und Modell. Er ergänzt nur Hinweise und Vorschläge."),
    Subject("proceeding_letter", "Schreiben zu einem Verfahren", (
        State("none", "Kein Schreiben", "Zu diesem Verfahren ist kein Schreiben erfasst."),
        State("open", "Fristen nicht geprüft", "Eine Person muss jede mögliche Frist eintragen oder verwerfen. Das Verfahren kann nicht enden."),
        State("done", "Geprüft", "Jede mögliche Frist ist eingetragen oder mit Grund verworfen."),
    ), "Eine eingetragene Frist gilt erst nach der Bestätigung durch eine zweite Person."),
    Subject("process_draft", "Entwurf eines Prozesses", (
        State("none", "Kein Entwurf", "Der angedachte Prozess ist nicht beschrieben."),
        State("stored", "Beschrieben", "Zweck, Ablauf, Entscheidungen und Daten sind als Fassung gespeichert."),
    ), "Für Prozesse, die noch nicht im Vorgangskatalog stehen."),
    Subject("death_report", "Online-Meldung eines Todesfalls", (
        State("none", "Keine Meldung", "Es wurde nichts gemeldet."),
        State("open", "Wartet auf Prüfung", "Eine Person prüft Angaben und Urkunde. Passt die Meldung zu einem Vertrag, ruhen Mahnungen und Lastschriften."),
        State("confirmed", "Todesfall erfasst", "Der Todesfall ist am Kunden erfasst, seine Folgen sind ausgeführt."),
        State("dismissed", "Ohne Folgen abgeschlossen", "Die Meldung traf nicht zu, der Schutz ist beendet."),
    )),
    Subject("policy_transfer", "Übertragung eines Vertrags", (
        State("none", "Keine Einladung", "Der Versicherungsnehmer hat niemanden eingeladen."),
        State("invited", "Eingeladen", "Der Code gilt, die neue Person hat noch nicht geantwortet."),
        State("consented", "Zugestimmt", "Der Wechsel wartet auf seinen Wirksamkeitstag."),
        State("rejected", "Abgelehnt", "Eine Regel hat abgelehnt. Neue Angaben oder eine Prüfung durch eine Person sind möglich."),
        State("referred", "Bei einer Person", "Eine Person entscheidet."),
        State("withdrawn", "Zurückgezogen", "Eine der beiden Seiten hat zurückgezogen."),
        State("expired", "Abgelaufen", "Die Einladung blieb ohne Antwort."),
        State("executed", "Ausgeführt", "Der Vertrag ist übergegangen."),
        State("closed", "Ohne Wechsel abgeschlossen", "Eine Person hat abgelehnt."),
    )),
    Subject("compliance_review", "Prüfauftrag", (
        State("none", "Kein Auftrag", "Für den Gegenstand ist keine Prüfung angelegt."),
        State("stored", "Angelegt", "Prüfgegenstand, Frage und Wortlaut der Vorschriften sind festgehalten."),
    ), "Den Stand der Prüfung zeigen die Befunde."),
    Subject("compliance_finding", "Fassung eines Prüfbefunds", (
        State("none", "Kein Befund", "Es ist kein Befund gespeichert."),
        State("proposed", "Entwurf", "Befund mit geprüften Zitaten wartet auf fachliche Prüfung."),
        State("released", "Freigegeben", "Eine Person mit der Rolle legal hat den Befund freigegeben. Er gilt weiter als nicht juristisch geprüft."),
        State("recheck", "Erneut zu prüfen", "Seit der Freigabe hat sich Prozess, Vorschrift, Interpretation oder Rechtsprechung geändert."),
        State("superseded", "Abgelöst", "Eine neuere Fassung ist an die Stelle getreten."),
        State("rejected", "Zurückgewiesen", "Eine Person hat den Befund mit Begründung zurückgewiesen."),
    ), "„Erneut zu prüfen“ entsteht beim Lesen, auch wenn sich der Katalog mit einer neuen Programmversion ändert."),
    Subject("decision_reason", "Fassung einer Begründung im Katalog", (
        State("none", "Keine Fassung", "Zur Kennung gibt es noch keinen Text."),
        State("proposed", "Vorschlag", "Wartet auf Freigabe und steht nicht zur Wahl."),
        State("released", "Freigegeben", "Steht bei Entscheidungen zur Wahl."),
        State("superseded", "Abgelöst", "Eine neuere Fassung ist freigegeben."),
        State("rejected", "Abgelehnt", "Eine Person mit der Rolle legal hat den Vorschlag abgelehnt."),
        State("retired", "Außer Kraft", "Steht nicht mehr zur Wahl, frühere Entscheidungen bleiben unverändert."),
    )),
    Subject("reason_gap", "Freitext ohne passende Begründung", (
        State("none", "Kein Freitext", "Eine Begründung aus dem Katalog passte."),
        State("open", "Offen", "Der Katalog ist noch nicht daraufhin geprüft."),
        State("proposed", "Übernommen", "Daraus entstand ein Vorschlag für den Katalog."),
        State("dismissed", "Erledigt", "Der Katalog braucht keinen weiteren Eintrag."),
    ), "Ein Freitext wird nie selbst zur Vorlage."),
    Subject("automation", "Automatischer Ablauf", (
        State("running", "Läuft", "Arbeitet mit einer freigegebenen Regelversion."),
        State("paused", "Angehalten", "Entscheidet nichts. Fälle warten bei einer Person."),
        State("unreleased", "Regel nicht freigegeben", "Zur geltenden Regelversion fehlen Test und Freigabe. Der Ablauf entscheidet nichts."),
    ), "Eine neue Programmversion mit geänderter Regel führt ohne Vorgang zu „Regel nicht freigegeben“."),
    Subject("ai_switch", "Schalter für KI-Modelle", (
        State("off", "Aus", "Über diesen Weg geht keine Anfrage hinaus. So beginnt jeder Schalter."),
        State("on", "An", "Zugelassene Anwendungen dürfen Anfragen stellen."),
    ), "Es gibt je einen Schalter für externe Anbieter und für den eigenen Modellserver."),
    Subject("ai_budget", "Monatsbudget für externe KI", (
        State("default", "Voreinstellung", "Es gilt die Grenze aus dem Programmcode."),
        State("set", "Festgelegt", "Die Geschäftsleitung hat eine Grenze festgelegt."),
    )),
    Subject("ai_path", "Freigabe eines KI-Weges", (
        State("none", "Nicht freigegeben", "Interne Angaben gehen über diesen Weg nicht hinaus."),
        State("released", "Freigegeben", "Die Rolle legal hat Vertrag, Aufbewahrung und Training geprüft."),
        State("expired", "Abgelaufen", "Die Frist ist um, oder der Anbieter verarbeitet in einer anderen Region. Der Weg ist gesperrt."),
        State("revoked", "Widerrufen", "Die Rolle legal hat die Freigabe beendet."),
    ), "Eine Freigabe endet ohne Vorgang mit ihrer Frist."),
    Subject("ai_assignment", "Modell einer KI-Anwendung", (
        State("none", "Kein Modell", "Die Anwendung stellt keine Anfragen. So beginnt jede Anwendung."),
        State("assigned", "Zugeordnet", "Die Anwendung fragt nur dieses Modell über diesen Weg."),
    )),
    Subject("cross_test", "Lauf „Modelle prüfen Modelle“", (
        State("none", "Nicht gestartet", "Es gibt noch keinen Lauf."),
        State("interrupted", "Unterbrochen", "Ein Modell war nicht erreichbar, Schalter oder Grenze griffen. Der Lauf kann fortgesetzt werden."),
        State("complete", "Abgeschlossen", "Alle erzeugten Fälle sind beantwortet."),
        State("adopted", "Übernommen", "Die Fälle gehören zum Bestand, an dem Modelle gemessen werden."),
    )),
    Subject("ai_model", "Freigabe eines Modells für eine Anwendung", (
        State("none", "Nicht freigegeben", "Das Modell arbeitet nicht für die Anwendung, auch nach bestandener Messung."),
        State("released", "Freigegeben", "Die Rolle legal hat das Modell nach bestandener Messung freigegeben. Die Technik darf es zuordnen."),
        State("outdated", "Beendet", "Regeln oder Fälle haben sich geändert, oder eine spätere Messung ist nicht bestanden. Das Modell ist gesperrt."),
        State("revoked", "Widerrufen", "Die Rolle legal hat die Freigabe beendet."),
    ), "Eine Freigabe gilt je Anwendung, Weg und Modell. Eine neue Regelversion beendet sie ohne Vorgang."),
    Subject("test_case", "Erzeugter Testfall zur Prüfung", (
        State("open", "Offen", "Zwei übereinstimmende Urteile fehlen noch."),
        State("decided", "Entschieden", "Zwei Personen stimmen überein."),
    )),
    Subject("automation_owner", "Zuständige für einen Ablauf", (
        State("none", "Nicht benannt", "Nur die Geschäftsleitung kann den Ablauf anhalten."),
        State("assigned", "Benannt", "Verantwortliche Person und Vertretung stehen fest."),
    )),
    Subject("automation_sample", "Stichprobe", (
        State("none", "Nicht gezogen", "Der Fall gehört zu keiner Stichprobe."),
        State("open", "Offen", "Eine Person muss die Entscheidung nachprüfen."),
        State("correct", "Richtig entschieden", "Die Prüfung ergab keine Abweichung."),
        State("deviation", "Abweichung", "Die Prüfung ergab eine Abweichung mit Beschreibung."),
    )),
    Subject("automation_report", "Bericht über automatische Abläufe", (
        State("none", "Kein Bericht", "Für den Monat ist noch kein Bericht gespeichert."),
        State("stored", "Gespeichert", "Die Kennzahlen des Monats stehen fest."),
    )),
    Subject("worklist_deputy", "Vertretung im Arbeitskorb", (
        State("none", "Nicht benannt", "Erinnerungen gehen an die Geschäftsleitung."),
        State("assigned", "Benannt", "Die Vertretung wird an nahe Fristen erinnert."),
    )),
    Subject("worklist_reminder", "Erinnerung an eine Frist", (
        State("none", "Keine", "Die Frist ist noch nicht nah oder der Fall hat keine."),
        State("sent", "Festgehalten", "Fall, Frist und Vertretung sind gespeichert."),
    )),
    Subject("legal_opinion", "Fassung eines Gutachtens zur Automatisierung", (
        State("none", "Kein Gutachten", "Zum Prozess ist kein Gutachten gespeichert."),
        State("proposed", "Vorschlag", "KI-erstellter Text mit geprüften Zitaten wartet auf Freigabe."),
        State("released", "Freigegeben", "Eine Person mit der Rolle legal hat das Gutachten freigegeben. Es gilt weiter als nicht juristisch geprüft."),
        State("recheck", "Erneut zu prüfen", "Seit der Freigabe hat sich ein Vorgang, eine Vorschrift, ein Beleg oder die Rechtsprechung geändert."),
        State("superseded", "Abgelöst", "Eine neuere Fassung ist an die Stelle getreten."),
        State("rejected", "Abgelehnt", "Eine Person hat das Gutachten mit Begründung abgelehnt."),
    ), "„Erneut zu prüfen“ entsteht beim Lesen, auch wenn sich der Katalog mit einer neuen Programmversion ändert."),
    Subject("agent_order", "Auftrag an den KI-Agenten", (
        State("none", "Kein Auftrag", "Der KI-Agent soll nichts prüfen."),
        State("waiting", "Wartet", "Der Auftrag wartet auf den Agenten oder nach einer Störung auf den nächsten Versuch."),
        State("done", "Abgeschlossen", "Der Agent hat alle Fragen beantwortet. Vorschläge warten als Entwurf auf Menschen."),
        State("partial", "Mit offenen Punkten", "Zu mindestens einem Punkt fehlt eine verwertbare Antwort. Menschen prüfen ihn selbst."),
        State("failed", "Gescheitert", "Der Lauf wurde mehrfach unterbrochen und wird nicht mehr wiederholt."),
    ), "Jede Antwort des Modells wird festgehalten, auch eine abgelehnte."),
    Subject("model_check", "Messung eines Sprachmodells", (
        State("none", "Nicht gemessen", "Das Modell hat die Prüffälle der Anwendung noch nicht durchlaufen."),
        State("interrupted", "Unterbrochen", "Das Modell war nicht erreichbar, Schalter oder Grenze griffen. Der nächste Start setzt die Messung fort."),
        State("passed", "Bestanden", "Die Rolle legal darf das Modell für die Anwendung freigeben."),
        State("failed", "Nicht bestanden", "Das Modell darf nicht für die Anwendung arbeiten."),
    ), "Die Prüffälle messen Texttreue und den Umgang mit Lücken, kein juristisches Fachwissen."),
    Subject("prediction_set", "Fallsammlung echter Urteile", (
        State("none", "Keine Sammlung", "Für die Urteilsvorhersage sind keine Fälle ausgewählt."),
        State("stored", "Gespeichert", "Fälle, erwartete Ausgänge und Vorschriften sind unveränderlich festgehalten."),
    ), "Eine neue Sammlung ersetzt keine alte. Ergebnisse sind nur innerhalb einer Sammlung vergleichbar."),
    Subject("model_prediction", "Lauf der Urteilsvorhersage", (
        State("none", "Nicht begonnen", "Das Modell hat zu dieser Sammlung keine Vorhersage getroffen."),
        State("open", "Unvollständig", "Antworten fehlen noch. Derselbe Befehl setzt den Lauf fort."),
        State("better", "Besser als die Vergleichswerte", "Auch der untere Rand der Trefferquote liegt über dem häufigsten Ausgang und dem Wortzähler."),
        State("not_better", "Kein belegter Vorsprung", "Der Vorsprung vor den Vergleichswerten fehlt oder kann Zufall sein."),
    ), "Das Ergebnis dient dem Vergleich von Modellen. Eine Freigabe folgt daraus nicht."),
    Subject("element_catalogue", "Schutzstufen der Kundenelemente", (
        State("none", "Nicht freigegeben", "Jedes Element gilt als unveränderlich. Varianten sind nicht erlaubt."),
        State("released", "Freigegeben", "Die Rolle legal hat die Schutzstufen dieses Katalogstands freigegeben."),
    ), "Eine geänderte Schutzliste braucht eine neue Freigabe."),
    Subject("experiment", "Experiment", (
        State("none", "Nicht eingetragen", "Das Experiment steht nicht im Register."),
        State("draft", "Entwurf", "Hypothese, Varianten, Kennzahlen und Laufzeit stehen fest. Es fehlt mindestens eine Freigabe."),
        State("approved", "Freigegeben", "Zwei Personen haben zugestimmt, eine davon mit der Rolle legal."),
        State("running", "Läuft", "Kunden im Portal sehen die zugeteilte Variante."),
        State("ended", "Beendet", "Die Laufzeit ist um. Alle sehen die Standardvariante."),
        State("shut_down", "Abgeschaltet", "Eine Person hat das Experiment abgeschaltet. Alle sehen die Standardvariante."),
    ), "Das Ende der Laufzeit wirkt sofort, der Tageslauf trägt es nach."),
    Subject("experiment_kind", "Testart", (
        State("none", "Nicht eingetragen", "Die Art steht nicht im Register."),
        State("draft", "Entwurf", "Eine Person hat freigegeben, die zweite fehlt."),
        State("approved", "Freigegeben", "Experimente innerhalb der Art starten ohne eigene Freigabe."),
        State("revoked", "Zurückgenommen", "Aus der Art startet nichts mehr, laufende Experimente sind abgeschaltet."),
    ), "Eine Art zurücknehmen darf jede Person allein."),
    Subject("experiment_participation", "Teilnahme eines Kunden an Experimenten", (
        State("none", "Keine Daten", "Zum Kunden sind keine Zuweisungen gespeichert."),
        State("assigned", "Zugeteilt", "Mindestens eine Variante ist unter einem Pseudonym zugeteilt."),
        State("objected", "Widersprochen", "Es wird nichts erfasst, bisherige Daten sind gelöscht."),
    ), "Ein freigegebener Löschlauf entfernt auch diese Daten."),
    Subject("product_analysis", "Eintrag der Produktentwicklung", (
        State("none", "Nicht vorhanden", "Schäden, Idee, Tarife oder Rechnung sind nicht gespeichert."),
        State("stored", "Gespeichert", "Der Eintrag ist unveränderlich. Eine neue Rechnung ergibt einen neuen Eintrag."),
    ), "Alle Schäden und Tarife sind erzeugt. Kein Eintrag wirkt auf Produkte, Verträge oder Beiträge."),
    Subject("market_source", "Marktquelle", (
        State("none", "Nicht eingetragen", "Die Quelle steht nicht im Register."),
        State("registered", "Eingetragen", "Die Quelle ist noch nicht geprüft."),
        State("manual", "Nur von Hand", "Angaben dürfen von Hand gelesen, aber nicht automatisch abgerufen werden."),
        State("approved", "Freigegeben", "Abrufe sind innerhalb der festgelegten Grenzen möglich."),
        State("rejected", "Abgelehnt", "Die Quelle wird nicht abgerufen."),
        State("blocked", "Abgewiesen", "Die Quelle hat einen Abruf abgewiesen. Weitere brauchen eine neue Prüfung."),
    )),
    Subject("market_insurer", "Versicherer im Verzeichnis", (
        State("none", "Nicht bekannt", "Der Versicherer stand noch nie im übernommenen Verzeichnis."),
        State("listed", "Verzeichnet", "Laut Verzeichnis in Deutschland tätig."),
        State("unlisted", "Nicht mehr verzeichnet", "Das neueste Verzeichnis nennt ihn nicht mehr. Frühere Einträge bleiben gespeichert."),
    )),
    Subject("market_provider", "Anbieter mit Website", (
        State("none", "Nicht bekannt", "Der Anbieter stand noch in keiner übernommenen Datei."),
        State("listed", "Eingetragen", "Website und Fundstellen stehen im Marktkatalog."),
        State("unlisted", "Entfallen", "Die neueste Datei nennt ihn nicht mehr. Frühere Einträge bleiben gespeichert."),
    )),
    Subject("market_page", "Seite eines Marktprodukts", (
        State("none", "Nicht eingetragen", "Die Adresse ist bei diesem Tarif nicht gespeichert."),
        State("registered", "Ohne Inhalt", "Die Seite ist eingetragen und noch nicht abgerufen."),
        State("to_check", "Zu prüfen", "Der neueste Text ist noch nicht mit den Angaben verglichen."),
        State("checked", "Geprüft", "Eine Person hat den neuesten Text geprüft."),
    )),
    Subject("market_tariff", "Tarifvorschlag", (
        State("none", "Nicht erkannt", "Der Name wurde auf dieser Seite noch nie erkannt."),
        State("proposed", "Vorgeschlagen", "Eine Regel hat den Tarif erkannt. Er zählt noch nicht als Angabe."),
        State("accepted", "Übernommen", "Eine Person hat daraus einen Tarif angelegt."),
        State("assigned", "Zugeordnet", "Der Vorschlag gehört zu einem schon eingetragenen Tarif."),
        State("rejected", "Abgelehnt", "Kein Tarif. Derselbe Name wird auf dieser Seite nicht erneut vorgeschlagen."),
    )),
    Subject("market_link", "Verknüpfung mit dem Anbieter", (
        State("none", "Nicht verknüpft", "Der Tarif trägt nur den eingetragenen Anbieternamen."),
        State("linked", "Verknüpft", "Der Tarif gehört zu einem Anbieter aus dem Verzeichnis."),
    )),
    Subject("market_value", "Angabe zu einem Marktprodukt", (
        State("none", "Nicht erfasst", "Zum Thema ist nichts gespeichert. Der Vergleich zeigt „nicht bekannt“."),
        State("current", "Geltend", "Neueste Angabe mit Quelle, Lesetag und Fundstelle."),
        State("superseded", "Abgelöst", "Eine neuere Angabe gilt, die frühere bleibt gespeichert."),
    )),
    Subject("legal_source", "Rechtsquelle", (
        State("none", "Nicht erfasst", "Die Quelle ist noch nicht abgerufen."),
        State("current", "Erfasst", "Die abgerufene Fassung ist gespeichert."),
        State("withdrawn", "Zurückgezogen", "Die Quelle hat die Entscheidung zurückgezogen. Der Text ist gelöscht, Kennung und Prüfsumme bleiben."),
    ), "Umgesetzt für Gesetze, EU-Rechtsakte, Entscheidungen und Positionen der Aufsicht. Ein Abruf ohne Änderung oder mit Fehler wird festgehalten, ändert aber nichts."),
    Subject("position_classification", "Einordnung einer Aufsichtsposition", (
        State("none", "Nicht eingeordnet", "Zur Position ist keine eigene Einordnung gespeichert."),
        State("draft", "Entwurf", "Eine Einordnung mit Begründung ist gespeichert und noch nicht freigegeben."),
        State("released", "Freigegeben", "Eine Person mit der Rolle legal hat die Einordnung freigegeben. Sie gilt weiter als nicht juristisch geprüft."),
    ), "Neue Fassungen, geänderte Erklärungen der BaFin und passende Urteile verlangen eine erneute Prüfung. Sie ändern den Zustand nicht."),
    Subject("legal_interpretation", "Fassung einer Interpretation", (
        State("none", "Keine Interpretation", "Zur Vorschrift ist keine eigene Aussage gespeichert."),
        State("proposed", "Vorschlag", "Aussage mit geprüften Belegen wartet auf Freigabe."),
        State("released", "Freigegeben", "Eine Person mit der Rolle legal hat die Aussage freigegeben. Sie gilt weiter als nicht juristisch geprüft."),
        State("recheck", "Erneut zu prüfen", "Seit der Freigabe hat sich die Vorschrift, ein Beleg oder die Rechtsprechung geändert."),
        State("superseded", "Abgelöst", "Eine neuere Fassung ist an die Stelle getreten."),
        State("rejected", "Abgelehnt", "Eine Person hat die Aussage mit Begründung abgelehnt."),
    ), "„Erneut zu prüfen“ entsteht beim Lesen aus den gespeicherten Quellen, auch wenn ein schon gespeicherter künftiger Wortlaut in Kraft tritt."),
    Subject("supervisory_report", "Quartalsbericht", (
        State("none", "Kein Bericht", "Für das Quartal gibt es keine Fassung."),
        State("draft", "Entwurf", "Kennzahlen, Prüfungen und offene Punkte stehen fest und warten auf die Geschäftsleitung."),
        State("approved", "Freigegeben", "Die Geschäftsleitung hat die Fassung freigegeben."),
        State("returned", "Zurückgegeben", "Die Geschäftsleitung hat die Fassung mit Begründung zurückgegeben."),
        State("superseded", "Abgelöst", "Eine neuere Fassung ist an die Stelle getreten."),
    ), "Interner Bericht ohne Übermittlung an Behörden. Jede Fassung hat einen eigenen Stand."),
    Subject("annuity", "Rente nach einem Personenschaden", (
        State("none", "Keine Rente", "Zu diesem Teilschaden ist keine Rente festgesetzt."),
        State("proposed", "Wartet auf Freigabe", "Festgesetzt, aber Rückstellung oder zweite Person fehlen. Es fließt kein Geld."),
        State("rejected", "Abgelehnt", "Die zweite Person hat die Festsetzung mit Begründung abgelehnt."),
        State("running", "Läuft", "Fällige Raten zahlt der Tageslauf. Eine Person prüft spätestens nach zwölf Monaten."),
        State("ended", "Beendet", "Der letzte Zeitraum ist vorbei. Neue Raten entstehen nicht."),
    ), "Ändern und beenden kann nur eine Person, eine zweite gibt frei."),
    Subject("health_staff", "Zulassung für Gesundheitsakten", (
        State("none", "Nicht zugelassen", "Diese Person öffnet keine Gesundheitsakte."),
        State("admitted", "Zugelassen", "Diese Person kann für einzelne Akten zuständig werden."),
        State("ended", "Beendet", "Alle Zuständigkeiten dieser Person sind ohne Wirkung."),
    )),
    Subject("health_case", "Gesundheitsakte", (
        State("none", "Keine Akte", "Zu diesem Personenschaden sind keine Gesundheitsdaten gespeichert."),
        State("open", "Angelegt", "Nur Zuständige lesen die Akte. Jeder Zugriff steht im Protokoll."),
    )),
    Subject("health_consent", "Einwilligung in die Erhebung von Gesundheitsdaten", (
        State("none", "Keine Einwilligung", "Von dieser Stelle darf keine Unterlage kommen."),
        State("valid", "Gültig", "Unterlagen dieser Stelle dürfen gespeichert werden."),
        State("withdrawn", "Widerrufen", "Ab jetzt dürfen keine weiteren Unterlagen kommen."),
    ), "Eine Einwilligung für eine einzelne Anfrage deckt genau eine Unterlage."),
    Subject("expert", "Sachverständige Stelle", (
        State("none", "Nicht zugelassen", "Diese Stelle erhält keine Aufträge."),
        State("admitted", "Zugelassen", "Die Regel kann diese Stelle beauftragen."),
        State("ended", "Zulassung beendet", "Keine neuen Aufträge. Laufende bleiben bestehen."),
    )),
    Subject("expert_commission", "Auftrag für ein Gutachten", (
        State("none", "Kein Auftrag", "Es ist niemand beauftragt."),
        State("commissioned", "Beauftragt", "Die Stelle hat eine Frist für das Gutachten."),
        State("report", "Gutachten liegt vor", "Eine Person würdigt es. Am Schaden ändert es nichts von selbst."),
        State("withdrawn", "Zurückgezogen", "Der Auftrag endete ohne Gutachten."),
    )),
    Subject("board_resolution", "Beschluss der Geschäftsleitung", (
        State("none", "Kein Beschluss", "Zu dieser Entscheidung liegt nichts vor."),
        State("open", "Offen", "Es fehlen Stimmen. Zwei verschiedene Mitglieder der Geschäftsleitung müssen zustimmen."),
        State("adopted", "Beschlossen", "Zwei Mitglieder der Geschäftsleitung haben zugestimmt."),
        State("rejected", "Abgelehnt", "Ein Mitglied der Geschäftsleitung hat mit Begründung abgelehnt."),
    )),
    Subject("key_function_change", "Wechsel in einer Schlüsselfunktion", (
        State("none", "Kein Wechsel", "Es ist keine Besetzung oder Abberufung beschlossen."),
        State("unreported", "Nicht angezeigt", "Der Wechsel ist beschlossen, die Anzeige an die Behörde ist nicht eingetragen."),
        State("reported", "Angezeigt", "Tag und Zeichen der Anzeige sind eingetragen."),
    ), "Wer im Amt ist, folgt aus den beschlossenen Wechseln und ihrem Beginn."),
    Subject("incident", "Vorfall", (
        State("none", "Kein Vorfall", "Es wurde nichts gemeldet oder erkannt."),
        State("reported", "Nicht eingestuft", "Der Zeitpunkt der Kenntnis steht fest, die Fristen laufen."),
        State("assessed", "In Arbeit", "Eine Person hat eingestuft. Offene Meldungen und Schreiben stehen mit Frist beim Vorfall."),
        State("closed", "Abgeschlossen", "Alle Pflichten sind erfüllt, Ursache und Vorbeugung sind festgehalten."),
    )),
    Subject("backup", "Sicherung", (
        State("none", "Keine Sicherung", "An diesem Tag wurde noch nichts gesichert."),
        State("stored", "Gespeichert", "Die Kopien liegen mit Prüfsummen am Ort der Sicherungen."),
        State("passed", "Probe bestanden", "Sie ließ sich vollständig wiederherstellen."),
        State("failed", "Probe gescheitert", "Die wiederhergestellten Daten weichen ab oder sind nicht lesbar."),
        State("removed", "Gelöscht", "Die Aufbewahrung von 14 Tagen ist vorbei."),
    )),
    Subject("system_register", "Stand des Systemverzeichnisses", (
        State("none", "Nicht erfasst", "Dieser Stand ist noch nicht gespeichert."),
        State("stored", "Gespeichert", "Der Stand bleibt unverändert, Änderungen ergeben einen neuen."),
    )),
    Subject("service_provider", "Dienstleister", (
        State("none", "Nicht eingestuft", "Art, Bedeutung und beauftragte Person stehen noch nicht fest."),
        State("assessed", "Eingestuft", "Art der Leistung und beauftragte Person sind eingetragen. Jede Änderung ist ein neuer Eintrag."),
    ), "Ein eingetragenes Vertragsende wirkt am genannten Tag."),
    Subject("privacy_document", "Datenschutz-Nachweise", (
        State("none", "Nicht gespeichert", "Es gibt keine Fassung."),
        State("saved", "Gespeichert", "Die Fassung wartet auf den Rat des Datenschutzes."),
        State("advised", "Beraten", "Der Rat liegt vor. Die Geschäftsleitung bestätigt die Fassung mit einem Beschluss."),
    ), "Bestätigt ist sie mit dem angenommenen Beschluss."),
    Subject("product_dossier", "Unterlagen zur Produktfreigabe", (
        State("none", "Nicht gespeichert", "Zu dieser Version liegen keine Unterlagen vor."),
        State("saved", "Gespeichert", "Die Unterlagen warten auf die Stellungnahme der Versicherungsmathematik."),
        State("advised", "Begutachtet", "Die Stellungnahme liegt vor. Die Geschäftsleitung gibt die Version mit einem Beschluss frei."),
    ), "Freigegeben ist die Version mit dem angenommenen Beschluss."),
    Subject("product_stop", "Verkaufsstopp", (
        State("none", "Nicht angehalten", "Niemand hat den Verkauf angehalten."),
        State("stopped", "Angehalten", "Es entstehen keine neuen Angebote. Verträge und gespeicherte Angebote gelten weiter."),
    ), "Eine Freigabe mit neuen Unterlagen beendet die Wirkung."),
    Subject("product_metrics", "Kennzahlen eines Produkts", (
        State("none", "Nicht gemessen", "Für diesen Zeitraum gibt es keine Kennzahlen."),
        State("normal", "Ohne Abweichung", "Alle Kennzahlen liegen in ihren Grenzen oder die Menge ist zu klein."),
        State("deviating", "Mit Abweichung", "Mindestens eine Kennzahl überschreitet ihre Grenze."),
    )),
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
    """Alle Pfade eines Vorfalls. ``step`` nennt den Übergang, zu dem ein Pfad gehört.

    Die Bedingung beschriftet in der Webapp den Verbinder zum Endzustand. Sie muss die Ausgänge daher unterscheiden.
    """
    result = [{"key": f"{t.subject}.{source}>{event_code}>{t.subject}.{target}", "subject": t.subject, "from": source, "to": target,
               "unchanged": t.target is None, "condition": t.condition, "step": step}
              for step, t in enumerate(transitions) for source, target in t.pairs()]
    if len({path["key"] for path in result}) != len(result):
        raise ValueError("Jeder Pfad eines Vorfalls darf nur einmal vorkommen.")
    outcomes = {}
    for path in result:
        outcomes.setdefault((path["subject"], path["from"]), []).append(path["condition"])
    if any(len(conditions) > 1 and ("" in conditions or len(set(conditions)) != len(conditions)) for conditions in outcomes.values()):
        raise ValueError("Führt ein Startzustand zu mehreren Ausgängen, benötigt jeder Ausgang seine eigene Bedingung.")
    return result
