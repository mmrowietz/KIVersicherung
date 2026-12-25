"""Schreiben an den Kunden, wenn der Versicherer eine Klage gegen ihn abwehrt. Vor einem echten Betrieb rechtlich zu prüfen."""
VERSION = "abwehr-demo-v1"
TITLES = {"opening": "Wir übernehmen Ihre Verteidigung zum Schaden", "result": "Stand der Klage gegen Sie zum Schaden"}


def _about(claim, item, positions):
    where = f"{item['kind_label']}, {item['body']}" + (f", Aktenzeichen {item['reference']}" if item["reference"] else "")
    return [f"Verfahren: {where}", f"Schadentag: {claim['occurred_on']}", f"Police: {claim['policy_id']}",
            f"Betroffene Teilschäden: {', '.join(f'Nr. {position}' for position in positions)}"]


def opening(claim, item, positions, excess):
    """``excess`` nennt Forderung und Leistungsgrenze, wenn die Forderung darüber liegt. Die geschädigte Person bleibt ungenannt."""
    return ["Gegen Sie wurde Klage erhoben oder ein Mahnbescheid beantragt. Wir führen dieses Verfahren für Sie.", *_about(claim, item, positions), "",
            "Das übernehmen wir:", "- Wir prüfen den Anspruch und wehren ihn ab, soweit er nicht berechtigt ist.",
            "- Wir tragen die nötigen Kosten der Verteidigung. Sie mindern die Leistungsgrenze Ihres Vertrags nicht.", "",
            "Das brauchen wir von Ihnen:", "- Leiten Sie uns jedes Schreiben des Gerichts oder der Gegenseite noch am selben Tag weiter. Gerichte setzen kurze Fristen.",
            "- Sagen Sie uns sofort, wenn bereits eine Frist läuft.", "- Stimmen Sie sich mit uns ab, bevor Sie den Anspruch anerkennen, etwas zahlen oder sich einigen.",
            "- Nehmen Sie einen Termin wahr, wenn das Gericht Sie persönlich lädt.",
            *(["", f"Gefordert werden {excess[0]} {excess[2]}. Das ist mehr als die Leistungsgrenze von {excess[1]} {excess[2]} je Schaden. "
                   "Was darüber liegt, müssten Sie bei einer Verurteilung selbst zahlen. Sie können sich dazu unabhängig beraten lassen."] if excess else []),
            "", f"Fassung dieses Schreibens: {VERSION}"]


def result(claim, item, positions, *, content=None, changes=(), provisional=False):
    return [*_about(claim, item, positions), f"Ergebnis: {item['outcome_label']}.", *(["", "Das ändert sich:", *changes] if changes else []),
            *(["", "Erläuterung:", content] if content else []),
            *(["", "Das Urteil ist noch nicht rechtskräftig. Leiten Sie uns weiter jedes Schreiben sofort weiter."] if provisional else
              ["", "Dieses Verfahren ist beendet. Erhalten Sie dazu noch Post, leiten Sie sie uns bitte weiter."])]
