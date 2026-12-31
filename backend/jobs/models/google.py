"""Interactions-Schnittstelle von Google."""
from ...modules.ai.contract import Unusable
from .provider import MAX_OUTPUT, Provider, secret


def key():
    return secret("GEMINI_API_KEY")


def send(http, url, access, body):
    from google import genai
    client = genai.Client(api_key=access, vertexai=False, http_options={"base_url": url, "httpx_client": http, "api_version": "v1beta", "retry_options": {"attempts": 1}})
    client.interactions.create(**body, automatic_continuation=False)  # Sonst stellt das Paket bei langen Antworten weitere Anfragen.


def usage(found):
    """Google zählt das Denken getrennt von der Antwort, berechnet es aber wie sie."""
    counted = found["usage"]
    return counted["total_input_tokens"], counted["total_output_tokens"] + counted.get("total_thought_tokens", 0)


def body(model, request):
    system, *messages = request.messages
    steps = [{"type": "model_output" if item["role"] == "assistant" else "user_input", "content": [{"type": "text", "text": item["content"]}]} for item in messages]
    return {"model": model.name, "system_instruction": system["content"], "input": steps, "store": False,
            "generation_config": {"max_output_tokens": MAX_OUTPUT, "thinking_level": model.effort},
            "response_format": {"type": "text", "mime_type": "application/json", "schema": request.schema}}


def text(found):
    if (status := found["status"]) != "completed":
        raise Unusable({"incomplete": "Die Antwort des Modells ist abgeschnitten.", "requires_continuation": "Die Antwort des Modells ist abgeschnitten.",
                        "failed": "Der Anbieter hat die Antwort verweigert oder abgebrochen."}.get(status, "Die Antwort endete unerwartet."))
    return "".join(part["text"] for step in found["steps"] if step["type"] == "model_output" for part in step["content"] if part["type"] == "text")


PROVIDER = Provider("Google", "https://generativelanguage.googleapis.com", "google.genai", key, "GEMINI_API_KEY", body, send, usage, text)
