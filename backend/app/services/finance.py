"""Real profit: unit economics per product and period P&L from recorded data.

All money values in EUR. Nothing here is a forecast: the P&L only sums orders,
refunds and expenses that exist in the database. Simulated rows are counted
only while simulation mode is on.
"""
from __future__ import annotations

import calendar
from collections import defaultdict
from datetime import datetime, timedelta

from sqlmodel import Session, select

from ..models import Expense, Order, OrderItem, Product, ReturnRequest, utcnow
from .app_settings import get_app_settings


def charm_price(value: float, ending: float = 0.99) -> float:
    if value <= 0:
        return 0.0
    base = int(value)
    price = base + ending
    return round(price if price >= value - 0.5 else price + 1, 2)


def unit_economics(sale_price_gross: float, purchase: float, shipping: float, cfg: dict,
                   country: str = "DE", ad_cost: float | None = None) -> dict:
    fees = cfg["fees"]
    kleinunternehmer = cfg["business"].get("kleinunternehmer", False)
    vat_rate = 0.0 if kleinunternehmer else cfg["vat"].get(country, 19.0) / 100
    net_revenue = sale_price_gross / (1 + vat_rate)
    vat = sale_price_gross - net_revenue
    payment_fee = sale_price_gross * fees["payment_pct"] / 100 + fees["payment_fixed"]
    platform_fee = sale_price_gross * fees["platform_pct"] / 100
    ads = fees["ad_cost_per_order"] if ad_cost is None else ad_cost
    # Expected return loss: refunded goods are usually not resellable in dropshipping.
    return_loss = fees["return_rate_pct"] / 100 * (purchase + shipping)
    landed = purchase + shipping
    profit = net_revenue - landed - payment_fee - platform_fee - ads - return_loss
    breakeven_ads = net_revenue - landed - payment_fee - platform_fee - return_loss
    return {
        "sale_price_gross": round(sale_price_gross, 2),
        "vat_rate_pct": round(vat_rate * 100, 1),
        "vat": round(vat, 2),
        "net_revenue": round(net_revenue, 2),
        "purchase": round(purchase, 2),
        "shipping": round(shipping, 2),
        "payment_fee": round(payment_fee, 2),
        "platform_fee": round(platform_fee, 2),
        "ad_cost": round(ads, 2),
        "expected_return_loss": round(return_loss, 2),
        "profit": round(profit, 2),
        "margin_pct": round(profit / net_revenue * 100, 1) if net_revenue else 0.0,
        "max_ad_cost_breakeven": round(breakeven_ads, 2),
    }


def suggested_price(purchase: float, shipping: float, cfg: dict) -> float:
    return charm_price((purchase + shipping) * cfg["pricing"]["markup_factor"], cfg["pricing"]["charm_ending"])


def _period(days: int | None, start: datetime | None, end: datetime | None) -> tuple[datetime, datetime]:
    end = end or utcnow()
    start = start or (end - timedelta(days=days or 30))
    return start, end


def profit_and_loss(session: Session, days: int | None = 30, start: datetime | None = None,
                    end: datetime | None = None) -> dict:
    cfg = get_app_settings(session)
    include_sim = cfg["simulation_mode"]
    start, end = _period(days, start, end)

    q = select(Order).where(Order.created_at >= start, Order.created_at <= end)
    if not include_sim:
        q = q.where(Order.is_simulated == False)  # noqa: E712
    orders = [o for o in session.exec(q).all() if o.status != "cancelled"]

    gross = sum(o.total for o in orders)
    vat = sum(o.total - o.total / (1 + o.vat_rate / 100) for o in orders)
    cogs = sum(o.supplier_cost for o in orders)
    shipping = sum(o.supplier_shipping_cost for o in orders)
    payment_fees = sum(o.payment_fee for o in orders)
    platform_fees = sum(o.platform_fee for o in orders)
    refunds = sum(o.refunded_amount for o in orders)
    refunds_net = sum(o.refunded_amount / (1 + o.vat_rate / 100) for o in orders)

    rq = select(ReturnRequest).where(ReturnRequest.created_at >= start, ReturnRequest.created_at <= end)
    if not include_sim:
        rq = rq.where(ReturnRequest.is_simulated == False)  # noqa: E712
    return_shipping = sum(r.return_shipping_cost for r in session.exec(rq).all())

    eq = select(Expense).where(Expense.date >= start, Expense.date <= end)
    if not include_sim:
        eq = eq.where(Expense.is_simulated == False)  # noqa: E712
    expenses = defaultdict(float)
    for e in session.exec(eq).all():
        expenses[e.category] += e.amount
    # Fixed monthly costs (hosting, AI APIs, tools), pro rata for the period.
    period_days = max((end - start).days, 1)
    fixed = {k: round(v * period_days / 30, 2) for k, v in cfg["fixed_costs_monthly"].items() if v}

    # profit = net revenue (after VAT) - every cost bucket. Refunds count net of VAT,
    # because the VAT on a refunded sale is reclaimed from the tax office.
    revenue_net = gross - vat
    total_costs = (cogs + shipping + payment_fees + platform_fees + refunds_net + return_shipping
                   + sum(expenses.values()) + sum(fixed.values()))
    profit = revenue_net - total_costs
    return {
        "period": {"start": start.isoformat(), "end": end.isoformat(), "days": period_days},
        "includes_simulated": include_sim,
        "orders": len(orders),
        "revenue_gross": round(gross, 2),
        "vat": round(vat, 2),
        "refunds_gross": round(refunds, 2),
        "revenue_net": round(gross - vat, 2),
        "costs": {
            "purchase": round(cogs, 2),
            "shipping": round(shipping, 2),
            "payment_fees": round(payment_fees, 2),
            "platform_fees": round(platform_fees, 2),
            "refunds_net": round(refunds_net, 2),
            "return_shipping": round(return_shipping, 2),
            **{f"expense_{k}": round(v, 2) for k, v in expenses.items()},
            **{f"fixed_{k}": v for k, v in fixed.items()},
        },
        "total_costs": round(total_costs, 2),
        "profit": round(profit, 2),
        "margin_pct": round(profit / (gross - vat) * 100, 1) if gross - vat > 0 else None,
        "avg_order_value": round(gross / len(orders), 2) if orders else None,
    }


def budget_status(session: Session) -> dict:
    """Spending this calendar month vs. the monthly budget, with a linear projection."""
    cfg = get_app_settings(session)
    now = utcnow()
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    q = select(Expense).where(Expense.date >= month_start)
    if not cfg["simulation_mode"]:
        q = q.where(Expense.is_simulated == False)  # noqa: E712
    spent = sum(e.amount for e in session.exec(q).all()) + sum(cfg["fixed_costs_monthly"].values())
    days_in_month = calendar.monthrange(now.year, now.month)[1]
    projected = spent / max(now.day, 1) * days_in_month
    budget = cfg["budget"]["monthly_eur"]
    warn_at = budget * cfg["budget"]["warn_at_pct"] / 100
    level = "ok"
    if spent >= budget or projected > budget:
        level = "critical" if spent >= budget else "warning"
    elif spent >= warn_at:
        level = "warning"
    return {"budget": budget, "spent": round(spent, 2), "projected": round(projected, 2),
            "remaining": round(budget - spent, 2), "level": level}


def product_profitability(session: Session, days: int = 90) -> list[dict]:
    cfg = get_app_settings(session)
    since = utcnow() - timedelta(days=days)
    rows: dict[int, dict] = {}
    q = select(OrderItem, Order).where(OrderItem.order_id == Order.id, Order.created_at >= since)
    for item, order in session.exec(q).all():
        if order.is_simulated and not cfg["simulation_mode"]:
            continue
        if item.product_id is None or order.status == "cancelled":
            continue
        r = rows.setdefault(item.product_id, {"units": 0, "revenue_net": 0.0, "costs": 0.0, "refunds": 0.0})
        share = (item.unit_price * item.quantity) / order.subtotal if order.subtotal else 1.0
        net = item.unit_price * item.quantity / (1 + order.vat_rate / 100)
        r["units"] += item.quantity
        r["revenue_net"] += net
        r["costs"] += item.unit_cost * item.quantity + share * (
            order.supplier_shipping_cost + order.payment_fee + order.platform_fee)
        r["refunds"] += share * order.refunded_amount / (1 + order.vat_rate / 100)
    out = []
    min_margin = cfg["thresholds"]["min_margin_pct"]
    for pid, r in rows.items():
        p = session.get(Product, pid)
        profit = r["revenue_net"] - r["costs"] - r["refunds"]
        margin = profit / r["revenue_net"] * 100 if r["revenue_net"] else None
        out.append({"product_id": pid, "title": p.title if p else f"#{pid}", "units": r["units"],
                    "revenue_net": round(r["revenue_net"], 2), "costs": round(r["costs"], 2),
                    "refunds": round(r["refunds"], 2), "profit": round(profit, 2),
                    "margin_pct": round(margin, 1) if margin is not None else None,
                    "unprofitable": margin is not None and margin < min_margin})
    return sorted(out, key=lambda x: x["profit"])


def daily_series(session: Session, days: int = 30) -> list[dict]:
    cfg = get_app_settings(session)
    since = (utcnow() - timedelta(days=days - 1)).replace(hour=0, minute=0, second=0, microsecond=0)
    q = select(Order).where(Order.created_at >= since)
    if not cfg["simulation_mode"]:
        q = q.where(Order.is_simulated == False)  # noqa: E712
    buckets = {(since + timedelta(days=i)).date().isoformat(): {"revenue": 0.0, "profit": 0.0, "orders": 0}
               for i in range(days)}
    for o in session.exec(q).all():
        if o.status == "cancelled":
            continue
        key = o.created_at.date().isoformat()
        if key not in buckets:
            continue
        net = o.total / (1 + o.vat_rate / 100)
        refunds_net = o.refunded_amount / (1 + o.vat_rate / 100)
        b = buckets[key]
        b["revenue"] += o.total
        b["profit"] += net - o.supplier_cost - o.supplier_shipping_cost - o.payment_fee - o.platform_fee - refunds_net
        b["orders"] += 1
    return [{"date": k, "revenue": round(v["revenue"], 2), "profit": round(v["profit"], 2), "orders": v["orders"]}
            for k, v in buckets.items()]
