"""The approval gate is the core safety promise: nothing binding happens without the user."""
import pytest
from fastapi import HTTPException

from app.services import actions
from app.services.actions import (
    ACTION_SPECS,
    decide_action,
    register_action,
    request_action,
)
from app.services.app_settings import get_app_settings, update_app_settings

CALLS: list[dict] = []


@register_action("test.noop", "low", "Testaktion")
def _noop(session, payload, simulate, cfg):  # noqa: ARG001
    CALLS.append({"payload": payload, "simulate": simulate})
    return {"ok": True}


@pytest.fixture(autouse=True)
def _reset_calls():
    CALLS.clear()


def test_high_risk_actions_are_registered_as_high():
    for t in ("supplier.place_order", "payment.refund", "supplier.switch", "store.publish"):
        assert ACTION_SPECS[t].risk == "high", t


def test_copilot_low_risk_waits_for_approval(session):
    a = request_action(session, "test.noop", "x", {"n": 1})
    assert a.status == "pending"
    assert CALLS == []


def test_high_risk_stays_pending_in_autopilot(session):
    update_app_settings(session, {"mode": "autopilot"})
    a = request_action(session, "payment.refund", "Erstattung", {"order_id": 1, "amount": 5})
    assert a.status == "pending"


def test_high_risk_can_never_be_allowlisted(session):
    with pytest.raises(HTTPException):
        update_app_settings(session, {"autopilot_allowlist": ["supplier.place_order"]})
    assert "supplier.place_order" not in get_app_settings(session)["autopilot_allowlist"]


def test_autopilot_runs_allowlisted_low_risk_action(session):
    update_app_settings(session, {"mode": "autopilot", "autopilot_allowlist": ["test.noop"]})
    a = request_action(session, "test.noop", "x", {"n": 2})
    assert a.status == "executed"
    assert a.decided_by == "autopilot"
    assert CALLS == [{"payload": {"n": 2}, "simulate": True}]


def test_autopilot_does_not_run_unlisted_action(session):
    update_app_settings(session, {"mode": "autopilot", "autopilot_allowlist": []})
    assert request_action(session, "test.noop", "x", {}).status == "pending"


def test_approve_and_reject(session):
    a = request_action(session, "test.noop", "x", {"n": 3})
    assert decide_action(session, a, approve=True).status == "executed"
    b = request_action(session, "test.noop", "y", {"n": 4})
    assert decide_action(session, b, approve=False).status == "rejected"
    assert [c["payload"]["n"] for c in CALLS] == [3]
    with pytest.raises(actions.ActionError):
        decide_action(session, b, approve=True)  # decided actions cannot be re-opened


def test_kill_switch_blocks_new_and_pending_actions(session):
    pending = request_action(session, "test.noop", "vorher", {})
    update_app_settings(session, {"kill_switch": True, "mode": "autopilot", "autopilot_allowlist": ["test.noop"]})
    new = request_action(session, "test.noop", "nachher", {})
    assert new.status == "blocked"
    assert decide_action(session, pending, approve=True).status == "blocked"
    assert CALLS == []


def test_executor_failure_is_recorded_not_raised(session):
    a = request_action(session, "payment.refund", "Erstattung", {"order_id": 999999, "amount": 5})
    done = decide_action(session, a, approve=True)
    assert done.status == "failed"
    assert "error" in done.result
