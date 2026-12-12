"""The single execution path for every outward side effect.

Agents and endpoints never call a connector that changes the outside world
(orders, payments, posts, e-mails, shop publishing) directly. They call
``request_action``. The gate decides, server-side:

* Kill switch on  -> blocked, nothing runs.
* risk == "high"  -> always waits for a human approval (payments, supplier
  orders, refunds, supplier switch, publishing legal pages).
* mode autopilot and type in the allowlist -> executed automatically.
* otherwise      -> waits for approval.

Execution itself checks the kill switch again and, in simulation mode,
calls the executor with ``simulate=True`` so no real request leaves the app.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from sqlmodel import Session

from ..models import Action, Notification, utcnow
from .app_settings import get_app_settings


class ActionError(Exception):
    """Raised by executors for expected failures (missing key, API error)."""


@dataclass
class ActionSpec:
    type: str
    risk: str  # low | medium | high
    label: str
    executor: Callable[..., dict]


ACTION_SPECS: dict[str, ActionSpec] = {}


def register_action(type_: str, risk: str, label: str):
    assert risk in ("low", "medium", "high")

    def deco(fn: Callable[..., dict]):
        ACTION_SPECS[type_] = ActionSpec(type_, risk, label, fn)
        return fn

    return deco


def notify(session: Session, title: str, message: str = "", level: str = "info",
           link: str = "", source: str = "") -> Notification:
    n = Notification(title=title, message=message, level=level, link=link, source=source)
    session.add(n)
    session.commit()
    session.refresh(n)
    return n


def request_action(session: Session, type_: str, title: str, payload: dict,
                   requested_by: str = "user", description: str = "") -> Action:
    if type_ not in ACTION_SPECS:
        raise ValueError(f"Unbekannter Aktionstyp: {type_}")
    spec = ACTION_SPECS[type_]
    cfg = get_app_settings(session)
    action = Action(type=type_, title=title, description=description, payload=payload,
                    risk=spec.risk, requested_by=requested_by)
    if cfg["kill_switch"]:
        action.status = "blocked"
        action.result = {"reason": "Not-Aus ist aktiv"}
    session.add(action)
    session.commit()
    session.refresh(action)

    if action.status == "blocked":
        return action
    auto = (cfg["mode"] == "autopilot" and spec.risk != "high"
            and type_ in cfg.get("autopilot_allowlist", []))
    if auto:
        action.status = "approved"
        action.decided_by = "autopilot"
        action.decided_at = utcnow()
        session.add(action)
        session.commit()
        return execute_action(session, action)
    notify(session, f"Freigabe nötig: {title}", spec.label, level="warning" if spec.risk == "high" else "info",
           link="/automations", source=requested_by)
    return action


def decide_action(session: Session, action: Action, approve: bool, decided_by: str = "user") -> Action:
    if action.status != "pending":
        raise ActionError(f"Aktion ist nicht offen (Status: {action.status})")
    action.decided_by = decided_by
    action.decided_at = utcnow()
    if not approve:
        action.status = "rejected"
        session.add(action)
        session.commit()
        return action
    action.status = "approved"
    session.add(action)
    session.commit()
    return execute_action(session, action)


def execute_action(session: Session, action: Action) -> Action:
    cfg = get_app_settings(session)
    if cfg["kill_switch"]:
        action.status = "blocked"
        action.result = {"reason": "Not-Aus ist aktiv"}
        session.add(action)
        session.commit()
        return action
    if action.status != "approved":
        raise ActionError("Nur freigegebene Aktionen können ausgeführt werden")
    spec = ACTION_SPECS[action.type]
    simulate = bool(cfg["simulation_mode"])
    try:
        result = spec.executor(session, dict(action.payload), simulate=simulate, cfg=cfg)
        action.status = "executed"
        action.result = result or {}
    except ActionError as exc:
        action.status = "failed"
        action.result = {"error": str(exc)}
        notify(session, f"Aktion fehlgeschlagen: {action.title}", str(exc), level="warning",
               link="/automations", source="actions")
    except Exception as exc:  # unexpected: keep the queue consistent
        action.status = "failed"
        action.result = {"error": f"{type(exc).__name__}: {exc}"}
        notify(session, f"Aktion fehlgeschlagen: {action.title}", str(exc), level="critical",
               link="/automations", source="actions")
    action.simulated = simulate
    action.executed_at = utcnow()
    session.add(action)
    session.commit()
    session.refresh(action)
    return action
