"""Manager Agent: coordinates the specialist agents and writes the daily briefing."""
from __future__ import annotations

from sqlmodel import select

from ..integrations.registry import integration_status
from ..llm import generate, llm_status
from ..models import Action, Issue, Product, Ticket
from ..services import finance
from ..services.media import ffmpeg_available
from .base import REGISTRY, Agent, Task, register

CYCLE = [
    ("trend", "scan"), ("supplier", "monitor"), ("supplier", "check_orders"), ("supplier", "forward_paid"),
    ("support", "fetch_inbox"), ("support", "triage"), ("finance", "report"),
]


def run_cycle(ctx) -> dict:
    mode = ctx.cfg["mode"]
    if mode == "manual" and ctx.trigger != "manual":
        return {"summary": "Manual Mode – Manager startet keine Agenten automatisch"}
    steps = list(CYCLE)
    if ffmpeg_available():
        steps.append(("video", "render_pending"))
    results = []
    for agent_key, task in steps:
        run = REGISTRY[agent_key].run(ctx.session, task, {}, trigger="manager")
        results.append({"agent": agent_key, "task": task, "status": run.status, "summary": run.summary})
        ctx.log(f"{agent_key}.{task}: {run.status} – {run.summary}")
    ok = sum(1 for r in results if r["status"] == "success")
    return {"summary": f"Zyklus ({mode}): {ok}/{len(results)} Aufgaben erfolgreich. Aktionen mit Außenwirkung "
                       "warten in der Freigabe-Queue.", "results": results}


def briefing(ctx) -> dict:
    session, cfg = ctx.session, ctx.cfg
    pending = session.exec(select(Action).where(Action.status == "pending")).all()
    issues = session.exec(select(Issue).where(Issue.status == "open")).all()
    escalated = session.exec(select(Ticket).where(Ticket.status == "escalated")).all()
    budget = finance.budget_status(session)
    pnl = finance.profit_and_loss(session, days=7)
    top = session.exec(select(Product).where(Product.status == "candidate", Product.score != None)  # noqa: E711
                       .order_by(Product.score.desc()).limit(3)).all()
    integ = integration_status(session)
    missing = [i["name"] for i in integ if i["status"] == "needs_key" and i["category"] in ("supplier", "research")]
    llm = llm_status(session)
    todo = []
    high = [a for a in pending if a.risk == "high"]
    if high:
        todo.append(f"{len(high)} wichtige Freigaben (Bestellungen/Zahlungen/Rechtliches) prüfen")
    if pending and len(pending) > len(high):
        todo.append(f"{len(pending) - len(high)} weitere Freigaben (Posts, E-Mails) prüfen")
    crit = [i for i in issues if i.severity == "critical"]
    if crit:
        todo.append(f"{len(crit)} kritische Probleme lösen: " + "; ".join(i.title for i in crit[:3]))
    if escalated:
        todo.append(f"{len(escalated)} eskalierte Kundenanfragen persönlich beantworten")
    if budget["level"] != "ok":
        todo.append(f"Budget: {budget['spent']:.2f} € von {budget['budget']:.2f} € (Prognose {budget['projected']:.2f} €)")
    if top:
        todo.append("Top-Kandidaten prüfen: " + ", ".join(f"{p.title[:30]} ({p.score:.0f})" for p in top))
    if missing:
        todo.append("Für echte Daten verbinden: " + ", ".join(missing[:4]))
    if not llm["available"]:
        todo.append("KI offline – Texte kommen aus Vorlagen. " + llm["message"])
    if cfg["simulation_mode"]:
        todo.append("Simulationsmodus aktiv – keine echten Bestellungen, Zahlungen oder Posts")
    facts = {"mode": cfg["mode"], "profit_7d": pnl["profit"], "orders_7d": pnl["orders"], "todo": todo}
    text = None
    res = generate(session, "You are the manager of a small dropshipping business. Write a short German morning "
                            "briefing (max 6 sentences) based only on these facts.", str(facts), max_tokens=350)
    if res:
        ctx.used(res.provider)
        text = res.text
    if not text:
        text = (f"Modus: {cfg['mode']}. Letzte 7 Tage: {pnl['orders']} Bestellungen, Gewinn {pnl['profit']:.2f} €. "
                + (f"Heute wichtig: {todo[0]}." if todo else "Keine offenen Punkte."))
    return {"summary": text, "todo": todo, "facts": facts}


@register
class ManagerAgent(Agent):
    key = "manager"
    name = "Manager Agent"
    role = "Koordiniert alle Agenten je nach Automatisierungsstufe und erstellt das tägliche Briefing."
    data_access = ["Alle Agenten-Ergebnisse", "Freigabe-Queue", "Probleme", "Finanzübersicht", "Integrationsstatus"]
    icon = "crown"

    def define_tasks(self):
        return [
            Task("cycle", "Arbeitszyklus", "Trends, Lieferanten, Bestellungen, Support und Finanzen nacheinander.",
                 run_cycle),
            Task("briefing", "Briefing", "Priorisierte To-do-Liste für heute.", briefing),
        ]
