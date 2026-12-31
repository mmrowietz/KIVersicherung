"""Responses-Schnittstelle von OpenAI."""
from ...modules.ai.contract import Unusable
from .provider import EFFORT, MAX_OUTPUT, Provider, secret


def headers():
    key = secret("OPENAI_API_KEY")
    return {"Authorization": f"Bearer {key}"} if key else {}


def body(model, request):
    system, *messages = request.messages
    return {"model": model.name, "max_output_tokens": MAX_OUTPUT, "instructions": system["content"], "input": messages, "store": False, "reasoning": {"effort": EFFORT},
            "text": {"format": {"type": "json_schema", "name": "antwort", "strict": True, "schema": request.schema}}}


def text(found):
    parts = [part for item in found["output"] if item["type"] == "message" for part in item["content"]]
    if any(part["type"] == "refusal" for part in parts):
        raise Unusable("Der Anbieter hat die Antwort verweigert.")
    if found["status"] != "completed":
        cut = (found.get("incomplete_details") or {}).get("reason") == "max_output_tokens"
        raise Unusable("Die Antwort des Modells ist abgeschnitten." if cut else "Die Antwort endete unerwartet.")
    return "".join(part["text"] for part in parts if part["type"] == "output_text")


PROVIDER = Provider("OpenAI", "https://api.openai.com/v1/responses", headers, "OPENAI_API_KEY", body, text)
