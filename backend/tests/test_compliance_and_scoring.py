import pytest

from app.models import Product
from app.services.app_settings import DEFAULTS
from app.services.compliance import check_marketing_text, check_product
from app.services.scoring import WEIGHTS, score_product


def test_weapons_spycams_and_fakes_are_blocked():
    for title in ("Elektroschocker Taser 5000", "Versteckte Kamera im Rauchmelder", "Designer Bag Replica 1:1"):
        assert check_product(title)["status"] == "blocked", title


def test_brand_names_are_blocked():
    r = check_product("Nike Sneaker Damen")
    assert r["status"] == "blocked"
    assert any(b["rule"] == "trademark" for b in r["blocks"])


def test_electronics_get_warning_with_obligations():
    r = check_product("LED Schreibtischlampe USB")
    assert r["status"] == "warning"
    rules = {w["rule"] for w in r["warnings"]}
    assert "electronics" in rules and "gpsr" in rules


def test_misleading_ad_claims_are_flagged():
    r = check_marketing_text("Heilt Rückenschmerzen garantiert! Nur heute, Bestseller mit 5 Sternen")
    assert r["status"] == "review"
    assert len(r["findings"]) >= 4
    assert check_marketing_text("Praktischer Organizer für die Küche.")["status"] == "ok"


def test_link_in_bio_is_not_an_environmental_claim():
    assert check_marketing_text("Alle Details im Shop. Link in Bio")["status"] == "ok"
    assert check_marketing_text("Mehr dazu: Link in der Bio")["status"] == "ok"
    assert check_marketing_text("Echte Bio-Baumwolle")["status"] == "review"


def test_score_without_data_is_none_not_invented():
    p = Product(title="Unbekanntes Ding", keyword="unbekannt")
    r = score_product(p, DEFAULTS)
    known = [c for c in r["breakdown"] if c["score"] is not None]
    assert r["coverage"] < 50
    assert {c["key"] for c in r["breakdown"]} == set(WEIGHTS)
    if not known:
        assert r["score"] is None


def test_score_uses_only_known_criteria():
    p = Product(title="Gewürzregal Organizer", keyword="gewürzregal", category="Küche", purchase_price=6.0,
                shipping_cost=3.0, shipping_days_min=7, shipping_days_max=12, market_price=24.99,
                market_price_source="manuell")
    r = score_product(p, DEFAULTS)
    assert r["score"] is not None and 0 <= r["score"] <= 100
    missing = [c for c in r["breakdown"] if c["score"] is None]
    assert all(c["value"] == "keine Daten" or c["confidence"] == "none" for c in missing)
    assert r["coverage"] < 100  # no demand data offline


def test_wikipedia_match_must_share_a_word():
    from app.integrations.public_data import _relevant

    assert not _relevant("fellbürste", "Stefan Felber")
    assert _relevant("nachtlicht", "Nachtlicht")
    assert _relevant("kühlmatte hund", "Haushund")


def test_support_reply_signature_matches_language():
    from app.services.content import finish_support_reply

    out = finish_support_reply("Bonjour,\n\nMerci.\n\nCordialement,\nDein Kundenservice\n[Votre nom]\n", "fr")
    assert out.endswith("Cordialement,\nLe service client")
    assert "Dein Kundenservice" not in out and "[Votre nom]" not in out


@pytest.mark.parametrize("text", ["Entdecke die Umweltfreundlichkeit unserer Rolle", "Aus nachhaltigen Materialien",
                                  "Ökologisch und gut", "Eco friendly lint roller", "100 % klimaneutraler Versand"])
def test_green_claims_in_all_word_forms_are_flagged(text):
    assert check_marketing_text(text)["status"] == "review"


def test_product_questions_in_any_language_are_escalated(session):
    from app.agents.base import REGISTRY
    from app.models import Ticket

    t = Ticket(customer_email="x@example.com", message="Hola, ¿sirve para pelo de gato largo?", subject="")
    session.add(t)
    session.commit()
    REGISTRY["support"].run(session, "triage", {}, trigger="manual")
    session.refresh(t)
    assert (t.language, t.intent, t.status) == ("es", "product_question", "escalated")
