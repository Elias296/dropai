"""System, settings, integrations, agents, approvals, automations, overview."""
from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Body, Depends, HTTPException
from sqlmodel import Session, func, select

from ..agents.base import REGISTRY
from ..db import get_session
from ..integrations.registry import BY_KEY, integration_status, run_test
from ..llm import llm_status
from ..models import (
    Action,
    AgentRun,
    Automation,
    Issue,
    Notification,
    Order,
    Product,
    Review,
    Store,
    StoreProduct,
    Ticket,
    VisitEvent,
    utcnow,
)
from ..security import set_secret
from ..services import finance
from ..services.actions import ACTION_SPECS, ActionError, decide_action
from ..services.app_settings import (
    get_app_settings,
    live_mode_blockers,
    update_app_settings,
)
from ..services.simulation import clear_simulated

router = APIRouter(prefix="/api")


def get_or_404(session: Session, model, id_: int):
    obj = session.get(model, id_)
    if not obj:
        raise HTTPException(404, f"{model.__name__} nicht gefunden")
    return obj


# ------------------------------------------------------------------ overview
@router.get("/overview")
def overview(days: int = 30, session: Session = Depends(get_session)):
    cfg = get_app_settings(session)
    sim = cfg["simulation_mode"]
    since = utcnow() - timedelta(days=days)
    pnl = finance.profit_and_loss(session, days=days)
    vq = select(func.count()).select_from(VisitEvent).where(VisitEvent.created_at >= since, VisitEvent.entry == True)  # noqa: E712
    if not sim:
        vq = vq.where(VisitEvent.is_simulated == False)  # noqa: E712
    visits = session.exec(vq).one()
    oq = select(func.count()).select_from(Order).where(Order.created_at >= since, Order.channel == "own")
    if not sim:
        oq = oq.where(Order.is_simulated == False)  # noqa: E712
    own_orders = session.exec(oq).one()
    rq = select(Review).where(Review.approved == True)  # noqa: E712
    if not sim:
        rq = rq.where(Review.is_simulated == False)  # noqa: E712
    reviews = session.exec(rq).all()
    runs = session.exec(select(AgentRun).order_by(AgentRun.started_at.desc()).limit(12)).all()
    # Looked up on its own: frequent runs (support every 15 min) push it out of the recent list within hours.
    briefing = session.exec(select(AgentRun).where(AgentRun.agent == "manager", AgentRun.task == "briefing",
                                                   AgentRun.status == "success")
                            .order_by(AgentRun.started_at.desc()).limit(1)).first()
    notes = session.exec(select(Notification).order_by(Notification.created_at.desc()).limit(10)).all()
    pending = session.exec(select(Action).where(Action.status == "pending").order_by(Action.created_at.desc())).all()
    return {
        "mode": cfg["mode"], "kill_switch": cfg["kill_switch"], "simulation_mode": sim,
        "pnl": pnl,
        "budget": finance.budget_status(session),
        "series": finance.daily_series(session, days),
        "visitors": visits,
        "conversion_rate": round(own_orders / visits * 100, 2) if visits else None,
        "rating": {"avg": round(sum(r.rating for r in reviews) / len(reviews), 2) if reviews else None,
                   "count": len(reviews)},
        "active_automations": session.exec(select(func.count()).select_from(Automation)
                                           .where(Automation.enabled == True)).one(),  # noqa: E712
        "automations_running": not cfg["kill_switch"] and cfg["mode"] != "manual",
        "pending_actions": [a.model_dump() for a in pending[:8]],
        "pending_count": len(pending),
        "open_issues": session.exec(select(func.count()).select_from(Issue).where(Issue.status == "open")).one(),
        "open_tickets": session.exec(select(func.count()).select_from(Ticket)
                                     .where(Ticket.status.in_(["open", "draft_ready", "escalated"]))).one(),
        "products": {
            "candidates": session.exec(select(func.count()).select_from(Product).where(Product.status == "candidate")).one(),
            "listed": session.exec(select(func.count()).select_from(StoreProduct)).one(),
        },
        "stores": session.exec(select(func.count()).select_from(Store)).one(),
        "agent_runs": [r.model_dump() for r in runs],
        "briefing": briefing.model_dump() if briefing else None,
        "notifications": [n.model_dump() for n in notes],
        "unread_notifications": session.exec(select(func.count()).select_from(Notification)
                                             .where(Notification.read == False)).one(),  # noqa: E712
        "llm": llm_status(session),
    }


# ------------------------------------------------------------------ settings
@router.get("/settings")
def read_settings(session: Session = Depends(get_session)):
    cfg = get_app_settings(session)
    return {"settings": cfg, "live_mode_blockers": live_mode_blockers(cfg),
            "action_types": [{"type": s.type, "risk": s.risk, "label": s.label} for s in ACTION_SPECS.values()]}


@router.patch("/settings")
def patch_settings(patch: dict = Body(...), session: Session = Depends(get_session)):
    cfg = update_app_settings(session, patch)
    llm_status(session, force=True)
    return {"settings": cfg, "live_mode_blockers": live_mode_blockers(cfg)}


@router.post("/kill-switch")
def kill_switch(active: bool = Body(..., embed=True), session: Session = Depends(get_session)):
    cfg = update_app_settings(session, {"kill_switch": active})
    if active:
        blocked = 0
        for a in session.exec(select(Action).where(Action.status.in_(["pending", "approved"]))).all():
            a.status, a.result = "blocked", {"reason": "Not-Aus aktiviert"}
            session.add(a)
            blocked += 1
        session.add(Notification(title="Not-Aus aktiviert", level="critical",
                                 message=f"Alle Automatisierungen gestoppt, {blocked} offene Aktionen blockiert."))
        session.commit()
    else:
        session.add(Notification(title="Not-Aus aufgehoben", level="info", message="Automationen laufen wieder."))
        session.commit()
    return {"kill_switch": cfg["kill_switch"]}


# ------------------------------------------------------------------ integrations
@router.get("/integrations")
def integrations(session: Session = Depends(get_session)):
    return integration_status(session)


@router.put("/integrations/secrets")
def save_secrets(values: dict[str, str] = Body(...), session: Session = Depends(get_session)):
    allowed = {c.name for i in BY_KEY.values() for c in i.creds}
    for name, value in values.items():
        if name not in allowed:
            raise HTTPException(400, f"Unbekanntes Feld {name}")
        set_secret(session, name, value.strip())
    if "cj_api_key" in values:
        set_secret(session, "cj_access_token", "")
    return integration_status(session)


@router.post("/integrations/{key}/test")
def test_integration(key: str, session: Session = Depends(get_session)):
    if key not in BY_KEY:
        raise HTTPException(404, "Unbekannte Integration")
    return run_test(session, key)


@router.get("/llm/status")
def llm(session: Session = Depends(get_session)):
    return llm_status(session, force=True)


# ------------------------------------------------------------------ notifications
@router.get("/notifications")
def notifications(limit: int = 50, session: Session = Depends(get_session)):
    return session.exec(select(Notification).order_by(Notification.created_at.desc()).limit(limit)).all()


@router.post("/notifications/read-all")
def read_all(session: Session = Depends(get_session)):
    for n in session.exec(select(Notification).where(Notification.read == False)).all():  # noqa: E712
        n.read = True
        session.add(n)
    session.commit()
    return {"ok": True}


# ------------------------------------------------------------------ agents
@router.get("/agents")
def agents(session: Session = Depends(get_session)):
    out = []
    for agent in REGISTRY.values():
        d = agent.describe()
        last = session.exec(select(AgentRun).where(AgentRun.agent == agent.key)
                            .order_by(AgentRun.started_at.desc()).limit(1)).first()
        d["last_run"] = last.model_dump() if last else None
        d["runs_total"] = session.exec(select(func.count()).select_from(AgentRun).where(AgentRun.agent == agent.key)).one()
        out.append(d)
    return out


@router.post("/agents/{key}/run")
def run_agent(key: str, body: dict = Body(...), session: Session = Depends(get_session)):
    if key not in REGISTRY:
        raise HTTPException(404, "Unbekannter Agent")
    task = body.get("task", "")
    if task not in REGISTRY[key].tasks:
        raise HTTPException(400, f"Unbekannte Aufgabe {task}")
    run = REGISTRY[key].run(session, task, body.get("params") or {}, trigger="manual")
    return run


@router.get("/agent-runs")
def agent_runs(agent: str = "", limit: int = 50, session: Session = Depends(get_session)):
    q = select(AgentRun).order_by(AgentRun.started_at.desc()).limit(limit)
    if agent:
        q = q.where(AgentRun.agent == agent)
    return session.exec(q).all()


# ------------------------------------------------------------------ approvals
@router.get("/actions")
def actions(status: str = "", limit: int = 100, session: Session = Depends(get_session)):
    q = select(Action).order_by(Action.created_at.desc()).limit(limit)
    if status:
        q = q.where(Action.status == status)
    return session.exec(q).all()


@router.post("/actions/{action_id}/{decision}")
def decide(action_id: int, decision: str, session: Session = Depends(get_session)):
    if decision not in ("approve", "reject"):
        raise HTTPException(400, "approve oder reject")
    action = get_or_404(session, Action, action_id)
    if decision == "approve" and get_app_settings(session)["kill_switch"]:
        raise HTTPException(409, "Not-Aus ist aktiv – erst aufheben")
    try:
        return decide_action(session, action, decision == "approve", decided_by="user")
    except ActionError as exc:
        raise HTTPException(409, str(exc)) from exc


# ------------------------------------------------------------------ automations
@router.get("/automations")
def automations(session: Session = Depends(get_session)):
    return session.exec(select(Automation).order_by(Automation.id)).all()


@router.patch("/automations/{auto_id}")
def patch_automation(auto_id: int, body: dict = Body(...), session: Session = Depends(get_session)):
    auto = get_or_404(session, Automation, auto_id)
    if "enabled" in body:
        auto.enabled = bool(body["enabled"])
    if "interval_minutes" in body:
        auto.interval_minutes = max(5, int(body["interval_minutes"]))
    session.add(auto)
    session.commit()
    session.refresh(auto)
    return auto


@router.post("/automations/{auto_id}/run")
def run_automation(auto_id: int, session: Session = Depends(get_session)):
    auto = get_or_404(session, Automation, auto_id)
    if get_app_settings(session)["kill_switch"]:
        raise HTTPException(409, "Not-Aus ist aktiv – Automatisierungen sind gestoppt")
    run = REGISTRY[auto.agent].run(session, auto.task, auto.params or {}, trigger="manual")
    auto.last_run_at, auto.last_status = utcnow(), run.status
    session.add(auto)
    session.commit()
    return run


# ------------------------------------------------------------------ simulation data
@router.post("/simulation/demo")
def demo(session: Session = Depends(get_session)):
    """One-click demo: products, store, campaign and 30 days of simulated activity."""
    cfg = get_app_settings(session)
    if not cfg["simulation_mode"]:
        raise HTTPException(409, "Nur im Simulationsmodus möglich")
    if session.exec(select(Store).where(Store.is_simulated == True)).first():  # noqa: E712
        raise HTTPException(409, "Demo-Daten sind schon angelegt. Lösche sie zuerst unter Einstellungen → Testdaten.")
    from ..services.simulation import seed_history

    research = REGISTRY["research"].run(session, "search", {"keyword": "haushalt", "limit": 8})
    for pid in research.output.get("created", [])[:6]:
        p = session.get(Product, pid)
        if p.status == "candidate":
            p.status = "approved"
            session.add(p)
    session.commit()
    store_run = REGISTRY["shop"].run(session, "create_store", {"niche": "Smarter Haushalt", "name": "Haushelden"})
    store_id = store_run.output.get("store_id")
    if not store_id:
        raise HTTPException(500, f"Shop konnte nicht erstellt werden: {store_run.summary}")
    demo_store = session.get(Store, store_id)
    demo_store.is_simulated = True
    session.add(demo_store)
    session.commit()
    REGISTRY["shop"].run(session, "add_products", {"store_id": store_id})
    hist = seed_history(session, session.get(Store, store_id))
    first = session.exec(select(StoreProduct).where(StoreProduct.store_id == store_id)).first()
    if first:
        REGISTRY["marketing"].run(session, "plan_campaign", {"product_id": first.product_id, "store_id": store_id,
                                                             "variants": 2, "days": 7})
    REGISTRY["support"].run(session, "triage", {})
    REGISTRY["supplier"].run(session, "check_orders", {})
    return {"store_id": store_id, "history": hist}


@router.delete("/simulation")
def clear_sim(session: Session = Depends(get_session)):
    return clear_simulated(session)
