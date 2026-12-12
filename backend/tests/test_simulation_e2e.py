"""End-to-end run of the simulation demo through the HTTP API and the storefront."""
import pytest

from app.config import settings


@pytest.fixture
def demo(client):
    r = client.post("/api/simulation/demo")
    assert r.status_code == 200, r.text
    store = client.get("/api/stores").json()[0]
    return store


def test_demo_populates_everything(client, demo):
    ov = client.get("/api/overview")
    assert ov.status_code == 200, ov.text
    products = client.get("/api/products").json()
    assert len(products) >= 6
    assert all(p["is_simulated"] for p in products)
    assert client.get("/api/orders").json()
    assert client.get("/api/finance").status_code == 200
    assert client.get("/api/posts").json()
    assert client.get("/api/integrations").status_code == 200


def test_storefront_pages_render(client, demo):
    base = f"/store/{demo['slug']}"
    home = client.get(f"{base}/")
    assert home.status_code == 200
    assert "SIMULATIONSMODUS" in home.text
    sp = client.get(f"/api/stores/{demo['id']}").json()["products"][0]
    page = client.get(f"{base}/p/{sp['slug']}")
    assert page.status_code == 200 and "In den Warenkorb" in page.text
    cart = client.get(f"{base}/cart")
    assert "Zahlungspflichtig bestellen" in cart.text
    for p in ("faq", "about", "impressum", "privacy", "terms", "withdrawal", "shipping"):
        assert client.get(f"{base}/page/{p}").status_code == 200, p
    imp = client.get(f"{base}/page/impressum").text
    assert "ENTWURF" in imp or "Entwurf" in imp  # unreviewed legal texts are marked


def test_simulated_checkout_creates_order_and_needs_terms(client, demo):
    base = f"/store/{demo['slug']}"
    sp = client.get(f"/api/stores/{demo['id']}").json()["products"][0]
    body = {"items": [{"slug": sp["slug"], "qty": 2}], "accept_terms": False, "accept_privacy": True,
            "customer": {"name": "Test Person", "email": "test@example.com", "country": "DE",
                         "address": {"line1": "Teststr. 1", "zip": "12345", "city": "Berlin"}}}
    assert client.post(f"{base}/api/checkout", json=body).status_code == 400
    body["accept_terms"] = True
    r = client.post(f"{base}/api/checkout", json=body)
    assert r.status_code == 200, r.text
    assert r.json()["simulated"] is True
    thanks = client.get(r.json()["redirect"])
    assert "Test-Bestellung" in thanks.text


def test_publish_requires_legal_review_and_approval(client, demo):
    r = client.post(f"/api/stores/{demo['id']}/publish")
    assert r.status_code in (400, 409), r.text
    client.patch(f"/api/stores/{demo['id']}", json={"legal_reviewed": True})
    r = client.post(f"/api/stores/{demo['id']}/publish")
    assert r.status_code == 200, r.text
    action = r.json()
    assert action["status"] == "pending" and action["risk"] == "high"
    r = client.post(f"/api/actions/{action['id']}/approve")
    assert r.json()["status"] == "executed", r.text
    assert r.json()["result"]["simulated"] is True
    # simulation only rehearses the publish: the shop stays a non-indexed preview
    assert client.get(f"/api/stores/{demo['id']}").json()["store"]["published"] is False


def test_kill_switch_endpoint_blocks_queue_and_agents(client, demo):
    r = client.post("/api/kill-switch", json={"active": True})
    assert r.status_code == 200
    pending = [a for a in client.get("/api/actions").json() if a["status"] == "pending"]
    assert pending == []
    run = client.post("/api/agents/research/run", json={"task": "search", "params": {"keyword": "küche"}})
    assert run.status_code == 200
    # manual runs still allowed for research (read-only), but nothing binding can execute
    auto_id = client.get("/api/automations").json()[0]["id"]
    assert client.post(f"/api/automations/{auto_id}/run").status_code == 409
    client.post("/api/kill-switch", json={"active": False})
    assert client.post(f"/api/automations/{auto_id}/run").status_code == 200


def test_scheduler_skips_everything_during_kill_switch(session):
    from app.services.app_settings import update_app_settings
    from app.services.scheduler import ensure_automations, run_due

    ensure_automations(session)
    update_app_settings(session, {"kill_switch": True, "mode": "autopilot"})
    assert run_due(session) == []


def test_clear_simulation_removes_sim_data(client, demo):
    assert client.post("/api/simulation/demo").status_code == 409  # no second demo store
    assert client.delete("/api/simulation").status_code == 200
    assert client.get("/api/products").json() == []
    assert client.get("/api/orders").json() == []
    assert client.get("/api/stores").json() == []
    assert client.post("/api/simulation/demo").status_code == 200


def test_overview_keeps_briefing_after_many_later_runs(client, session):
    from datetime import timedelta

    from app.models import AgentRun, utcnow

    t0 = utcnow() - timedelta(hours=6)
    session.add(AgentRun(agent="manager", task="briefing", status="success",
                         output={"todo": ["Freigaben prüfen"]}, started_at=t0))
    # A newer failed briefing must not hide the last good to-do list.
    session.add(AgentRun(agent="manager", task="briefing", status="error", started_at=t0 + timedelta(minutes=5)))
    for i in range(20):  # e.g. support triage every 15 min
        session.add(AgentRun(agent="support", task="triage", status="success",
                             started_at=t0 + timedelta(minutes=15 * (i + 1))))
    session.commit()

    ov = client.get("/api/overview").json()
    assert all(r["agent"] != "manager" for r in ov["agent_runs"])  # pushed out of the recent list
    assert ov["briefing"]["status"] == "success"
    assert ov["briefing"]["output"]["todo"] == ["Freigaben prüfen"]


def test_overview_without_briefing(client):
    assert client.get("/api/overview").json()["briefing"] is None


def test_api_token_is_enforced_when_set(client, monkeypatch):
    monkeypatch.setattr(settings, "api_token", "geheim")
    assert client.get("/api/overview").status_code == 401
    assert client.get("/api/overview", headers={"Authorization": "Bearer geheim"}).status_code == 200
    assert client.get("/health").status_code == 200
