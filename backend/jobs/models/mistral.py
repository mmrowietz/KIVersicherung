"""Chat-Completions-Schnittstelle von Mistral."""
from ...modules.ai.contract import Unusable
from .provider import MAX_OUTPUT, Provider, secret


def key():
    return secret("MISTRAL_API_KEY")


def send(http, url, access, body):
    from mistralai.client import Mistral
    Mistral(api_key=access, server_url=url, client=http, retry_config=None).chat.complete(**body)


def usage(found):
    return found["usage"]["prompt_tokens"], found["usage"]["completion_tokens"]


def body(model, request):
    found = {"model": model.name, "messages": list(request.messages), "max_tokens": MAX_OUTPUT,
             "response_format": {"type": "json_schema", "json_schema": {"name": "antwort", "strict": True, "schema": request.schema}}}
    return found | ({"reasoning_effort": model.effort} if model.effort else {})


def text(found):
    choice = found["choices"][0]
    if (reason := choice["finish_reason"]) != "stop":
        raise Unusable("Die Antwort des Modells ist abgeschnitten." if reason in ("length", "model_length") else "Die Antwort endete unerwartet.")
    content = choice["message"]["content"]  # Mit Denken eine Liste, sonst Text
    return content if isinstance(content, str) else "".join(part["text"] for part in content if part["type"] == "text")


PROVIDER = Provider("Mistral", "https://api.mistral.ai", "mistralai", key, "MISTRAL_API_KEY", body, send, usage, text)
