"""Versand der Einladungen: direkt nach dem Abschluss und erneut im Tageslauf."""
from ...database import access_store, oversight_store
from ...modules.oversight.register import INVITATIONS


def send_due(path=None, policy_id=None):
    """Sendet alle offenen Einladungen oder nur die zu einem Vertrag. Ein Fehler betrifft nur seinen Auftrag, der offen bleibt."""
    done, failed = {}, 0
    for order_id in access_store.due_orders(path, policy_id):
        if not oversight_store.may_run(INVITATIONS, access_store.RULES.version, path):
            break
        try:
            outcome = access_store.send(order_id, path)
        except Exception as error:
            failed += 1
            print(f"Portalzugang {order_id}: {type(error).__name__}, Versand wird wiederholt.")
        else:
            if outcome:
                done[order_id] = outcome
    return done, failed


def after(result):
    """Lädt nach einem Abschluss ein und reicht sein Ergebnis durch. Die Einladung darf ihn nicht scheitern lassen."""
    try:
        if result.get("policy_id"):
            send_due(policy_id=result["policy_id"])
    except Exception as error:
        print(f"Einladungen: {type(error).__name__}, Versand wird wiederholt.")
    return result
