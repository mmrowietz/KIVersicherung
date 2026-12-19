"""Vorläufige Prozessprüfung anhand eines beispielhaften Regelkatalogs."""

from datetime import datetime, timezone

RULESET_ID = "documentation-example-v1"
RULES = (
    {"id": "description", "label": "Prozessbeschreibung", "prompt": "Ist der Ablauf dokumentiert?"},
    {"id": "responsibility", "label": "Verantwortlichkeit", "prompt": "Ist die zuständige Rolle dokumentiert?"},
    {"id": "review", "label": "Prüfnachweis", "prompt": "Liegt ein Nachweis der fachlichen Prüfung vor?"},
)


def _text(payload, key, *, required=False, limit=200):
    value = payload.get(key, "")
    if not isinstance(value, str) or len(value) > limit:
        raise ValueError(f"{key} muss Text mit höchstens {limit} Zeichen sein.")
    value = value.strip()
    if required and not value:
        raise ValueError(f"{key} fehlt.")
    return value


def assess(payload):
    """Erstellt einen Berichtsentwurf ohne verbindliches Rechtsurteil."""
    if not isinstance(payload, dict):
        raise ValueError("Ein JSON-Objekt wird erwartet.")
    process = _text(payload, "process", required=True)
    jurisdiction = _text(payload, "jurisdiction", required=True)
    authority = _text(payload, "authority")
    answers = payload.get("answers", {})
    if not isinstance(answers, dict):
        raise ValueError("answers muss ein Objekt sein.")

    findings = []
    for rule in RULES:
        answer = answers.get(rule["id"], {})
        if not isinstance(answer, dict):
            raise ValueError("Ungültige Prüfantwort.")
        status = answer.get("status", "unknown")
        if status not in ("yes", "no", "unknown"):
            raise ValueError("Ungültiger Prüfstatus.")
        reference = _text(answer, "reference", limit=300)
        if status == "yes" and not reference:
            raise ValueError(f"Für {rule['label']} fehlt die Nachweisreferenz.")
        result = {"yes": "documented", "no": "missing", "unknown": "unknown"}[status]
        findings.append({**rule, "result": result, "reference": reference})

    return {
        "reportType": "preliminary",
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "ruleset": RULESET_ID,
        "process": process,
        "jurisdiction": jurisdiction,
        "authority": authority,
        "assessment": "professional_review_required",
        "findings": findings,
        "limitations": "Beispielregeln zur Prozessdokumentation. Keine verbindliche Rechtsbewertung oder behördliche Freigabe.",
    }
