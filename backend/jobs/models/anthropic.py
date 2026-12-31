"""Messages-Schnittstelle von Anthropic."""
from ...modules.ai.contract import Unusable
from .provider import EFFORT, MAX_OUTPUT, Provider, secret


def headers():
    if key := secret("ANTHROPIC_API_KEY"):
        found = {"x-api-key": key}
    elif token := secret("ANTHROPIC_AUTH_TOKEN"):  # Kurzlebig, etwa aus ``ant auth print-credentials --access-token``
        found = {"Authorization": f"Bearer {token}"}
    else:
        return {}
    return found | {"anthropic-version": "2026-10-21"}


def _plain(schema):
    """Anthropic lehnt ``maxItems`` ab. Die Höchstzahl steht deshalb als Hinweis im Schema und wird beim Auswerten geprüft."""
    if isinstance(schema, list):
        return [_plain(item) for item in schema]
    if not isinstance(schema, dict):
        return schema
    result = {name: _plain(value) for name, value in schema.items() if name != "maxItems"}
    if isinstance(limit := schema.get("maxItems"), int):
        result["description"] = f"Höchstens {limit} Einträge." if limit else "Bleibt leer."
    return result


def body(model, request):
    system, *messages = request.messages
    return {"model": model.name, "max_tokens": MAX_OUTPUT, "system": system["content"], "messages": messages,
            "output_config": {"effort": EFFORT, "format": {"type": "json_schema", "schema": _plain(request.schema)}}}


def text(found):
    if (reason := found["stop_reason"]) != "end_turn":
        raise Unusable({"max_tokens": "Die Antwort des Modells ist abgeschnitten.", "refusal": "Der Anbieter hat die Antwort verweigert.",
                        "schema_enforcement_failed": "Die Antwort hält das Schema nicht ein."}.get(reason, "Die Antwort endete unerwartet."))
    return "".join(item["text"] for item in found["content"] if item["type"] == "text")


PROVIDER = Provider("Anthropic", "https://api.anthropic.com/v1/messages", headers, "ANTHROPIC_API_KEY oder ANTHROPIC_AUTH_TOKEN", body, text)
