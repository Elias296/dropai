from datetime import timedelta

import pytest

from app.models import Expense, Order, utcnow
from app.services import finance
from app.services.app_settings import DEFAULTS, update_app_settings


def test_unit_economics_regular_vat():
    r = finance.unit_economics(29.99, 8.0, 4.0, DEFAULTS, "DE")
    assert r["net_revenue"] == pytest.approx(25.20, abs=0.01)
    assert r["vat"] == pytest.approx(4.79, abs=0.01)
    assert r["payment_fee"] == pytest.approx(29.99 * 0.029 + 0.35, abs=0.01)
    # 25.2017 - 12 - 1.2197 - 0.6 (5 % expected return loss on 12 € landed cost)
    assert r["profit"] == pytest.approx(11.38, abs=0.01)


def test_unit_economics_kleinunternehmer_has_no_vat():
    cfg = {**DEFAULTS, "business": {**DEFAULTS["business"], "kleinunternehmer": True}}
    r = finance.unit_economics(29.99, 8.0, 4.0, cfg, "DE")
    assert r["vat"] == 0
    assert r["profit"] == pytest.approx(16.17, abs=0.01)


def test_ad_cost_lowers_profit_one_to_one():
    a = finance.unit_economics(20, 5, 3, DEFAULTS)
    b = finance.unit_economics(20, 5, 3, DEFAULTS, ad_cost=4)
    assert a["profit"] - b["profit"] == pytest.approx(4, abs=0.01)


def test_unprofitable_product_shows_negative_profit():
    assert finance.unit_economics(9.99, 8, 4, DEFAULTS)["profit"] < 0


def test_profit_and_loss_counts_every_cost(session):
    now = utcnow() - timedelta(hours=1)
    session.add(Order(number="T-1", status="delivered", total=119.0, vat_rate=19.0, supplier_cost=30.0,
                      supplier_shipping_cost=10.0, payment_fee=3.8, platform_fee=1.2, refunded_amount=0,
                      created_at=now))
    session.add(Order(number="T-2", status="refunded", total=59.5, vat_rate=19.0, supplier_cost=15.0,
                      supplier_shipping_cost=5.0, payment_fee=2.0, refunded_amount=59.5, created_at=now))
    session.add(Expense(category="ads", amount=20.0, date=now))
    session.commit()
    update_app_settings(session, {"fixed_costs_monthly": {"hosting": 30.0}})

    pl = finance.profit_and_loss(session, days=30)
    assert pl["orders"] == 2
    assert pl["revenue_gross"] == pytest.approx(178.5)
    assert pl["revenue_net"] == pytest.approx(150.0)
    assert pl["costs"]["refunds_net"] == pytest.approx(50.0)
    assert pl["costs"]["expense_ads"] == pytest.approx(20.0)
    fixed = pl["costs"]["fixed_hosting"]
    # 150 net - (45 goods + 15 shipping + 5.8 payment + 1.2 platform + 50 refunds + 20 ads + fixed)
    assert pl["profit"] == pytest.approx(150 - 137.0 - fixed, abs=0.02)


def test_simulated_orders_excluded_in_live_mode(session):
    session.add(Order(number="S-1", status="delivered", total=50.0, vat_rate=19.0, is_simulated=True,
                      created_at=utcnow() - timedelta(hours=1)))
    session.commit()
    assert finance.profit_and_loss(session, days=30)["orders"] == 1
    update_app_settings(session, {"simulation_mode": False, "operator": {
        "is_adult": True, "business_registered": True, "legal_review_ack": True}})
    assert finance.profit_and_loss(session, days=30)["orders"] == 0
