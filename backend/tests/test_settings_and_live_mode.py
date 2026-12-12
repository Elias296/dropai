import pytest
from fastapi import HTTPException

from app.services.app_settings import get_app_settings, update_app_settings


def test_simulation_is_default(session):
    cfg = get_app_settings(session)
    assert cfg["simulation_mode"] is True
    assert cfg["kill_switch"] is False
    assert cfg["mode"] == "copilot"


def test_live_mode_blocked_until_operator_questions_answered(session):
    with pytest.raises(HTTPException) as exc:
        update_app_settings(session, {"simulation_mode": False})
    assert len(exc.value.detail["reasons"]) == 3
    assert get_app_settings(session)["simulation_mode"] is True


def test_minor_needs_guardian_consent(session):
    patch = {"simulation_mode": False,
             "operator": {"is_adult": False, "business_registered": True, "legal_review_ack": True}}
    with pytest.raises(HTTPException) as exc:
        update_app_settings(session, patch)
    assert any("Erziehungsberechtigten" in r for r in exc.value.detail["reasons"])
    patch["operator"]["guardian_consent"] = True
    assert update_app_settings(session, patch)["simulation_mode"] is False


def test_adult_with_acknowledgements_can_go_live(session):
    cfg = update_app_settings(session, {"simulation_mode": False, "operator": {
        "is_adult": True, "business_registered": True, "legal_review_ack": True}})
    assert cfg["simulation_mode"] is False


def test_invalid_mode_rejected(session):
    with pytest.raises(HTTPException):
        update_app_settings(session, {"mode": "yolo"})


def test_init_db_adds_columns_missing_in_older_databases():
    from sqlalchemy import inspect, text

    from app.db import engine, init_db

    with engine.begin() as conn:
        conn.execute(text('ALTER TABLE "store" DROP COLUMN "is_simulated"'))
    assert "is_simulated" not in {c["name"] for c in inspect(engine).get_columns("store")}
    init_db()
    assert "is_simulated" in {c["name"] for c in inspect(engine).get_columns("store")}
