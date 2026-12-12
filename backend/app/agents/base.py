"""Agent framework: every agent declares its data access and its tasks.

Tasks only read data, compute, and create drafts. Anything with outside
effect goes through ``ctx.request_action`` (the approval gate).
"""
from __future__ import annotations

import traceback
from dataclasses import dataclass, field
from typing import Any, Callable

from sqlmodel import Session

from ..models import AgentRun, utcnow
from ..services.actions import notify, request_action
from ..services.app_settings import get_app_settings


@dataclass
class Param:
    name: str
    label: str
    type: str = "string"  # string | number | boolean | list | product | store | post | ticket
    default: Any = None
    required: bool = False


@dataclass
class Task:
    key: str
    label: str
    description: str
    fn: Callable[..., dict]
    params: list[Param] = field(default_factory=list)
    schedulable: bool = True


class AgentContext:
    def __init__(self, session: Session, agent: "Agent", run: AgentRun, trigger: str):
        self.session = session
        self.agent = agent
        self.run = run
        self.trigger = trigger
        self.cfg = get_app_settings(session)
        self.llm_used: set[str] = set()
        self._log: list[str] = []

    @property
    def simulate(self) -> bool:
        return bool(self.cfg["simulation_mode"])

    def log(self, msg: str) -> None:
        self._log.append(f"{utcnow().strftime('%H:%M:%S')} {msg}")

    def used(self, provider: str) -> None:
        if provider:
            self.llm_used.add(provider)

    def request_action(self, type_: str, title: str, payload: dict, description: str = ""):
        action = request_action(self.session, type_, title, payload, requested_by=f"agent:{self.agent.key}",
                                description=description)
        self.log(f"Aktion angefragt: {title} → {action.status}")
        return action

    def notify(self, title: str, message: str = "", level: str = "info", link: str = "") -> None:
        notify(self.session, title, message, level=level, link=link, source=f"agent:{self.agent.key}")


class Agent:
    key = ""
    name = ""
    role = ""
    data_access: list[str] = []
    icon = "bot"

    def __init__(self):
        self.tasks: dict[str, Task] = {t.key: t for t in self.define_tasks()}

    def define_tasks(self) -> list[Task]:
        return []

    def describe(self) -> dict:
        return {
            "key": self.key, "name": self.name, "role": self.role, "data_access": self.data_access,
            "icon": self.icon,
            "tasks": [{"key": t.key, "label": t.label, "description": t.description, "schedulable": t.schedulable,
                       "params": [p.__dict__ for p in t.params]} for t in self.tasks.values()],
        }

    def run(self, session: Session, task_key: str, params: dict | None = None, trigger: str = "manual") -> AgentRun:
        if task_key not in self.tasks:
            raise KeyError(f"{self.name} kennt die Aufgabe '{task_key}' nicht")
        task = self.tasks[task_key]
        params = {p.name: (params or {}).get(p.name, p.default) for p in task.params}
        run = AgentRun(agent=self.key, task=task_key, trigger=trigger, params=params)
        cfg = get_app_settings(session)
        if cfg["kill_switch"] and trigger != "manual":
            run.status, run.summary, run.finished_at = "blocked", "Not-Aus aktiv – automatischer Lauf gestoppt", utcnow()
            session.add(run)
            session.commit()
            return run
        session.add(run)
        session.commit()
        session.refresh(run)
        ctx = AgentContext(session, self, run, trigger)
        try:
            output = task.fn(ctx, **params) or {}
            run.status = "success"
            run.summary = str(output.pop("summary", "")) or "Fertig"
            run.output = output
        except Exception as exc:  # the run log must show every failure
            session.rollback()
            run = session.get(AgentRun, run.id)
            run.status = "error"
            run.summary = f"{type(exc).__name__}: {exc}"
            ctx.log(traceback.format_exc(limit=3))
        run.log = ctx._log
        run.llm_used = ", ".join(sorted(ctx.llm_used)) or "keine KI"
        run.finished_at = utcnow()
        session.add(run)
        session.commit()
        session.refresh(run)
        return run


REGISTRY: dict[str, Agent] = {}


def register(agent_cls):
    inst = agent_cls()
    REGISTRY[inst.key] = inst
    return agent_cls
