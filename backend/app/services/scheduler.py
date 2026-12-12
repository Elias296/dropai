"""Background scheduler for automations.

Runs only when: scheduler enabled, mode != manual, kill switch off.
Manual Mode   -> nothing runs automatically.
Copilot Mode  -> automations analyse and draft; actions wait for approval.
Autopilot     -> same, and allowlisted low-risk actions execute automatically.
"""
from __future__ import annotations

import logging
import threading
from datetime import timedelta

from sqlmodel import Session, select

from ..config import settings
from ..db import engine
from ..models import Automation, utcnow
from .app_settings import get_app_settings

log = logging.getLogger("dropai.scheduler")

DEFAULT_AUTOMATIONS = [
    ("trend_scan", "Trend-Scan", "Google-Trends je Land abrufen und Produkten zuordnen", "trend", "scan", 360, True),
    ("supplier_monitor", "Preis- & Lagerüberwachung", "Aktive Lieferantenangebote prüfen", "supplier", "monitor", 720, True),
    ("order_check", "Bestellungen & Tracking", "Tracking aktualisieren, Probleme erkennen", "supplier", "check_orders", 60, True),
    ("forward_paid", "Bezahlte Bestellungen vorlegen", "Lieferantenbestellung zur Freigabe vorlegen", "supplier",
     "forward_paid", 60, True),
    ("support_inbox", "Support-Postfach", "IMAP-Postfach abrufen", "support", "fetch_inbox", 15, True),
    ("support_triage", "Support-Triage", "Antwortentwürfe erstellen, Komplexes eskalieren", "support", "triage", 15, True),
    ("finance_report", "Finanzbericht", "Gewinn, Budget und Rentabilität prüfen", "finance", "report", 1440, True),
    ("manager_briefing", "Manager-Briefing", "Tägliche To-do-Liste", "manager", "briefing", 1440, True),
    ("marketing_images", "Marketing-Bilder", "Bilder für geplante Pins/Posts erzeugen", "marketing", "create_images", 240, False),
    ("video_render", "Video-Rendering", "Offene Kurzvideos rendern (FFmpeg)", "video", "render_pending", 120, False),
]


def ensure_automations(session: Session) -> None:
    existing = {a.key for a in session.exec(select(Automation)).all()}
    for key, name, desc, agent, task, interval, enabled in DEFAULT_AUTOMATIONS:
        if key not in existing:
            session.add(Automation(key=key, name=name, description=desc, agent=agent, task=task,
                                   interval_minutes=interval, enabled=enabled))
    session.commit()


def run_due(session: Session) -> list[str]:
    from ..agents.base import REGISTRY

    cfg = get_app_settings(session)
    if cfg["kill_switch"] or cfg["mode"] == "manual":
        return []
    ran = []
    now = utcnow()
    for auto in session.exec(select(Automation).where(Automation.enabled == True)).all():  # noqa: E712
        if auto.last_run_at and auto.last_run_at + timedelta(minutes=auto.interval_minutes) > now:
            continue
        run = REGISTRY[auto.agent].run(session, auto.task, auto.params or {}, trigger="schedule")
        auto.last_run_at, auto.last_status = utcnow(), run.status
        session.add(auto)
        session.commit()
        ran.append(f"{auto.key}:{run.status}")
        # re-check between runs: the user may have pressed the kill switch meanwhile
        if get_app_settings(session)["kill_switch"]:
            break
    return ran


class Scheduler:
    def __init__(self):
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if not settings.scheduler_enabled or self._thread:
            return
        self._thread = threading.Thread(target=self._loop, name="dropai-scheduler", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        # first tick after a short delay so the API is up before agents start
        while not self._stop.wait(settings.scheduler_tick_seconds):
            try:
                with Session(engine, expire_on_commit=False) as session:
                    ran = run_due(session)
                    if ran:
                        log.info("automations: %s", ", ".join(ran))
            except Exception:  # keep the loop alive; errors are logged per run
                log.exception("scheduler tick failed")


scheduler = Scheduler()
