"""Messages-Schnittstelle von Anthropic."""
from ...modules.ai.contract import Unusable
from .provider import MAX_OUTPUT, Provider, secret


def key():
    """Schlüssel oder ein kurzlebiger Token, etwa aus ``ant auth print-credentials --access-token``."""
    if found := secret("ANTHROPIC_API_KEY"):
        return {"api_key": found}
    return {"auth_token": found} if (found := secret("ANTHROPIC_AUTH_TOKEN")) else {}


def send(http, url, access, body):
    import anthropic
    anthropic.Anthropic(**access, base_url=url, http_client=http, timeout=http.timeout, max_retries=0).messages.create(**body)


def usage(found):
    return found["usage"]["input_tokens"], found["usage"]["output_tokens"]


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
            "output_config": {"effort": model.effort, "format": {"type": "json_schema", "schema": _plain(request.schema)}}}


def text(found):
    if (reason := found["stop_reason"]) != "end_turn":
        raise Unusable({"max_tokens": "Die Antwort des Modells ist abgeschnitten.", "refusal": "Der Anbieter hat die Antwort verweigert.",
                        "schema_enforcement_failed": "Die Antwort hält das Schema nicht ein."}.get(reason, "Die Antwort endete unerwartet."))
    return "".join(item["text"] for item in found["content"] if item["type"] == "text")


PROVIDER = Provider("Anthropic", "https://api.anthropic.com", "anthropic", key, "ANTHROPIC_API_KEY oder ANTHROPIC_AUTH_TOKEN", body, send, usage, text)
