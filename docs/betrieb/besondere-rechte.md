# Besondere Rechte befristen

Gutachten B26, Vorschlag 3. Besondere Rechte sind die Rollen `admin`, `technical`, `legal`, `management` und [`audit`](schluesselfunktionen.md#rolle-audit). Eine Person muss sie freigeben (Art. 5 DORA, § 23 VAG). Dauer und zweite Person sind am 1. Januar 2027 entschieden.

## Akzeptanzkriterien (Regel `besondere-rechte-v1`)

1. Jedes besondere Recht gilt 365 Tage ab der Freigabe, der letzte Tag eingeschlossen. Danach wirkt es nicht mehr, auch in laufenden Sitzungen.
2. In der Kontenverwaltung beantragt ein Admin die Vergabe oder Verlängerung, ein anderer gibt frei. Wer das Recht bekommt, gibt es nicht selbst frei.
3. Gibt es außer Antragsteller und Empfänger keinen wirksamen Admin, genügt eine Person. Im Verlauf steht dann nur ihre Freigabe ohne Antrag.
4. Entziehen darf ein Admin allein und sofort.
5. Läuft das Recht `admin` ab und hält es sonst niemand gültig, wirkt es weiter und wird als überfällig angezeigt. Ein nie freigegebener Antrag gilt nicht.
6. Rechte, die beim Einbau bestehen, gelten ab dann 365 Tage.
7. Anträge, Freigaben und Entzüge bleiben in `role_grants` gespeichert.
8. Die Kommandozeile `python3 -m backend.auth` gibt ohne zweite Person frei. Sie braucht Zugriff auf den Server und dient dem ersten Konto und dem Notfall.

## Grenzen

- Es gibt keine Erinnerung vor Ablauf und keinen Eintrag im Arbeitskorb. Die Kontenverwaltung zeigt das Ablaufdatum.
- Passwort zurücksetzen, Sperren und Freigeben eines Kontos brauchen weiter nur einen Admin.
