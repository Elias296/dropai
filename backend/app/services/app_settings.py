"""User-editable business settings stored as one JSON row.

All rates and fees here are editable defaults, not legal or tax advice.
"""
import copy

from fastapi import HTTPException
from sqlmodel import Session

from ..models import AppSetting, utcnow

DEFAULTS: dict = {
    "mode": "copilot",  # manual | copilot | autopilot
    "kill_switch": False,
    "simulation_mode": True,
    "operator": {
        # None = not answered yet. Live mode stays locked until answered.
        "is_adult": None,
        "guardian_consent": False,
        "business_registered": False,
        "legal_review_ack": False,
    },
    "business": {
        "name": "",
        "legal_name": "",
        "address": "",
        "email": "",
        "phone": "",
        "vat_id": "",
        "country": "DE",
        "kleinunternehmer": False,  # §19 UStG: no VAT charged
    },
    "fees": {
        "payment_pct": 2.9,
        "payment_fixed": 0.35,
        "platform_pct": 0.0,
        "ad_cost_per_order": 0.0,
        "return_rate_pct": 5.0,
    },
    "vat": {"DE": 19.0, "AT": 20.0, "CH": 8.1, "FR": 20.0, "NL": 21.0, "IT": 22.0, "ES": 21.0,
            "BE": 21.0, "PL": 23.0, "GB": 20.0, "US": 0.0},
    "budget": {"monthly_eur": 100.0, "warn_at_pct": 80.0},
    "fixed_costs_monthly": {"hosting": 0.0, "ai": 0.0, "tools": 0.0},
    "thresholds": {
        "min_margin_pct": 20.0,
        "max_shipping_days": 20,
        "price_change_alert_pct": 10.0,
        "low_stock": 20,
        "order_forward_hours": 24,
        "tracking_missing_days": 5,
    },
    "pricing": {"markup_factor": 2.5, "charm_ending": 0.99, "shipping_charged": 0.0},
    "markets": ["DE", "AT", "CH"],
    "languages": ["de", "en"],
    "llm": {
        "provider": "ollama",  # ollama | openai_compatible | none
        "base_url": "http://localhost:11434",
        "model": "llama3.2:3b",
        "openai_base_url": "",
        "openai_model": "",
        "temperature": 0.6,
        "timeout": 120,
    },
    # Action types the Autopilot may execute without asking. High-risk types are refused.
    "autopilot_allowlist": ["email.order_confirmation"],
}

_KEY = "app"


def _merge(base: dict, patch: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in patch.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def get_app_settings(session: Session) -> dict:
    row = session.get(AppSetting, _KEY)
    stored = row.value if row else {}
    return _merge(DEFAULTS, stored)


def live_mode_blockers(cfg: dict) -> list[str]:
    """Reasons why simulation mode may not be switched off yet."""
    op = cfg["operator"]
    reasons = []
    if op.get("is_adult") is None:
        reasons.append("Bitte in den Einstellungen angeben, ob du volljährig bist.")
    elif op.get("is_adult") is False and not op.get("guardian_consent"):
        reasons.append(
            "Minderjährige Betreiber: Zustimmung und Mitwirkung der Erziehungsberechtigten "
            "(und ggf. familiengerichtliche Genehmigung nach §112 BGB) muss vorliegen und bestätigt werden."
        )
    if not op.get("business_registered"):
        reasons.append("Gewerbeanmeldung (bzw. rechtliche Grundlage für den Verkauf) bestätigen.")
    if not op.get("legal_review_ack"):
        reasons.append("Bestätigen, dass Rechtstexte vor Veröffentlichung geprüft werden.")
    return reasons


def update_app_settings(session: Session, patch: dict) -> dict:
    from .actions import ACTION_SPECS  # local import to avoid cycle

    current = get_app_settings(session)
    new = _merge(current, patch)

    if new["mode"] not in ("manual", "copilot", "autopilot"):
        raise HTTPException(400, "Ungültiger Modus")
    bad = [t for t in new.get("autopilot_allowlist", [])
           if t not in ACTION_SPECS or ACTION_SPECS[t].risk == "high"]
    if bad:
        raise HTTPException(400, f"Diese Aktionen dürfen nie automatisch laufen: {', '.join(bad)}")
    if current["simulation_mode"] and new["simulation_mode"] is False:
        blockers = live_mode_blockers(new)
        if blockers:
            raise HTTPException(400, {"message": "Live-Modus gesperrt", "reasons": blockers})

    row = session.get(AppSetting, _KEY) or AppSetting(key=_KEY)
    row.value = new
    row.updated_at = utcnow()
    session.add(row)
    session.commit()
    return new
