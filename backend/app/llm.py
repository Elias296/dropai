"""LLM access: local Ollama (default, free) or any OpenAI-compatible endpoint.

If no model is reachable, ``generate`` returns None and callers fall back to
deterministic templates. Output is then labelled ``generated_by="template"``
so it is never presented as AI output.
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass

import httpx
from sqlmodel import Session

from .security import get_secret
from .services.app_settings import get_app_settings

GUARDRAILS = (
    "Rules: Never invent numbers, sales figures, reviews, testimonials, certifications, "
    "delivery dates or guarantees. Only use facts given in the prompt. No health or medical claims. "
    "No superlatives you cannot prove ('best', 'No. 1'). If information is missing, say so."
)

_status_cache: dict = {"at": 0.0, "value": None}


@dataclass
class LLMResult:
    text: str
    provider: str  # e.g. "ollama:llama3.2:3b"


def llm_status(session: Session, force: bool = False) -> dict:
    if not force and _status_cache["value"] and time.time() - _status_cache["at"] < 60:
        return _status_cache["value"]
    cfg = get_app_settings(session)["llm"]
    status = {"provider": cfg["provider"], "available": False, "models": [], "model": "", "message": ""}
    try:
        if cfg["provider"] == "ollama":
            r = httpx.get(f"{cfg['base_url'].rstrip('/')}/api/tags", timeout=3)
            models = [m["name"] for m in r.json().get("models", [])]
            status["models"] = models
            status["model"] = cfg["model"]
            if cfg["model"] in models or any(m.split(":")[0] == cfg["model"] for m in models):
                status["available"] = True
                status["message"] = "Ollama läuft, Modell vorhanden"
            elif models:
                status["message"] = f"Modell '{cfg['model']}' fehlt. Vorhanden: {', '.join(models)}"
            else:
                status["message"] = f"Ollama läuft, aber kein Modell installiert (ollama pull {cfg['model']})"
        elif cfg["provider"] == "openai_compatible":
            key = get_secret(session, "openai_api_key")
            status["model"] = cfg["openai_model"]
            if cfg["openai_base_url"] and cfg["openai_model"]:
                r = httpx.get(f"{cfg['openai_base_url'].rstrip('/')}/models",
                              headers={"Authorization": f"Bearer {key}"} if key else {}, timeout=5)
                status["available"] = r.status_code == 200
                status["message"] = "Endpunkt erreichbar" if status["available"] else f"HTTP {r.status_code}"
            else:
                status["message"] = "Basis-URL und Modell fehlen"
        else:
            status["message"] = "KI deaktiviert – Vorlagen werden verwendet"
    except (httpx.HTTPError, ValueError) as exc:
        status["message"] = f"Nicht erreichbar: {exc.__class__.__name__}. Ollama starten: 'ollama serve'"
    _status_cache.update(at=time.time(), value=status)
    return status


def generate(session: Session, system: str, prompt: str, json_mode: bool = False,
             max_tokens: int = 900) -> LLMResult | None:
    status = llm_status(session)
    if not status["available"]:
        return None
    cfg = get_app_settings(session)["llm"]
    messages = [{"role": "system", "content": f"{system}\n\n{GUARDRAILS}"},
                {"role": "user", "content": prompt}]
    try:
        if cfg["provider"] == "ollama":
            body = {"model": cfg["model"], "messages": messages, "stream": False,
                    "options": {"temperature": cfg["temperature"], "num_predict": max_tokens}}
            if json_mode:
                body["format"] = "json"
            r = httpx.post(f"{cfg['base_url'].rstrip('/')}/api/chat", json=body, timeout=cfg["timeout"])
            r.raise_for_status()
            return LLMResult(r.json()["message"]["content"].strip(), f"ollama:{cfg['model']}")
        key = get_secret(session, "openai_api_key")
        body = {"model": cfg["openai_model"], "messages": messages, "temperature": cfg["temperature"],
                "max_tokens": max_tokens}
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        r = httpx.post(f"{cfg['openai_base_url'].rstrip('/')}/chat/completions", json=body,
                       headers={"Authorization": f"Bearer {key}"} if key else {}, timeout=cfg["timeout"])
        r.raise_for_status()
        return LLMResult(r.json()["choices"][0]["message"]["content"].strip(), f"openai:{cfg['openai_model']}")
    except (httpx.HTTPError, KeyError, ValueError):
        _status_cache["value"] = None  # re-probe next time
        return None


def generate_json(session: Session, system: str, prompt: str, max_tokens: int = 1200) -> tuple[dict | None, str]:
    res = generate(session, system, prompt + "\nAnswer with valid JSON only.", json_mode=True,
                   max_tokens=max_tokens)
    if not res:
        return None, "template"
    return parse_json(res.text), res.provider


def parse_json(text: str) -> dict | None:
    try:
        return json.loads(text)
    except ValueError:
        m = re.search(r"\{.*\}", text, re.S)
        if m:
            try:
                return json.loads(m.group(0))
            except ValueError:
                return None
    return None
