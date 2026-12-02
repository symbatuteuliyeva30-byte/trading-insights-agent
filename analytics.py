"""
analytics.py - the "calculator" of the agent.

Every number the agent reports comes from a function in this file.
The AI model never does maths itself: it calls these functions (its tools),
reads the results and writes the commentary.

Data: Google Merchandise Store public GA4 sample (Nov 2020 - Jan 2021),
exported from BigQuery with the five SQL queries in sql/queries.sql.
A "week" is Monday to Sunday, identified by its Monday date (e.g. "2020-11-23").
"""

from __future__ import annotations

import math
import re
from pathlib import Path

import pandas as pd

DATA_DIR = Path(__file__).parent / "data"


# ---------------------------------------------------------------------------
# Loading the data
# ---------------------------------------------------------------------------

def _load(name: str) -> pd.DataFrame:
    df = pd.read_csv(DATA_DIR / name)
    if "week_start" in df.columns:
        df["week_start"] = df["week_start"].astype(str)
    return df


WEEKLY = _load("revenue_bridge.csv")          # one row per week (query 4)
BY_COUNTRY_DEVICE = _load("kpi_by_country_device.csv")  # query 1
FUNNEL = _load("funnel_weekly.csv")            # query 2
CATEGORIES = _load("category_weekly.csv")      # query 3
PRODUCTS = _load("product_funnel.csv")         # query 5 (whole period)

WEEKS = sorted(WEEKLY["week_start"].unique().tolist())


def _pct_change(new: float, old: float) -> float | None:
    """Percentage change from old to new, e.g. 38156 -> 47897 = 25.5."""
    if old in (0, None) or pd.isna(old):
        return None
    return round(float(new / old - 1) * 100, 1)


def _previous_week(week: str) -> str | None:
    i = WEEKS.index(week)
    return WEEKS[i - 1] if i > 0 else None


def _check_week(week: str) -> None:
    if week not in WEEKS:
        raise ValueError(f"Unknown week {week!r}. Available weeks: {', '.join(WEEKS)}")


# ---------------------------------------------------------------------------
# Tool 1: which weeks exist
# ---------------------------------------------------------------------------

def list_weeks() -> dict:
    """All available weeks with their revenue, so the agent can pick one."""
    rows = WEEKLY[["week_start", "revenue_usd"]].to_dict("records")
    return {
        "weeks": rows,
        "note": "Weeks start on Monday. The first week (2020-10-26) only has data from 1 Nov, "
                "so treat it as partial.",
    }


# ---------------------------------------------------------------------------
# Tool 2: headline KPIs
# ---------------------------------------------------------------------------

def get_weekly_kpis(week: str) -> dict:
    """Sessions, orders, revenue, conversion and AOV vs the previous week."""
    _check_week(week)
    prev = _previous_week(week)
    cur = WEEKLY[WEEKLY.week_start == week].iloc[0]
    out = {
        "week_start": week,
        "previous_week_start": prev,
        "sessions": int(cur.sessions),
        "orders": int(cur.orders),
        "revenue_usd": round(float(cur.revenue_usd), 2),
        "conversion_pct": round(float(cur.orders / cur.sessions) * 100, 2),   # orders / sessions
        "aov_usd": round(float(cur.revenue_usd / cur.orders), 2) if cur.orders else None,  # revenue / orders
    }
    if prev:
        p = WEEKLY[WEEKLY.week_start == prev].iloc[0]
        out["previous"] = {
            "sessions": int(p.sessions),
            "orders": int(p.orders),
            "revenue_usd": round(float(p.revenue_usd), 2),
            "conversion_pct": round(float(p.orders / p.sessions) * 100, 2),
            "aov_usd": round(float(p.revenue_usd / p.orders), 2) if p.orders else None,
        }
        out["change_pct"] = {
            "sessions": _pct_change(cur.sessions, p.sessions),
            "orders": _pct_change(cur.orders, p.orders),
            "revenue_usd": _pct_change(cur.revenue_usd, p.revenue_usd),
            "aov_usd": _pct_change(out["aov_usd"] or 0, out["previous"]["aov_usd"] or 0),
        }
        out["change_pts"] = {
            "conversion_pct": round(out["conversion_pct"] - out["previous"]["conversion_pct"], 2)
        }
        out["revenue_change_usd"] = round(float(cur.revenue_usd - p.revenue_usd), 2)
    return out


# ---------------------------------------------------------------------------
# Tool 3: revenue bridge (what drove the change)
# ---------------------------------------------------------------------------

def get_revenue_bridge(week: str) -> dict:
    """
    Splits the week-on-week revenue change into three effects that add up exactly:
      revenue = sessions x conversion rate x average order value
      traffic effect    = (S1 - S0) x CR0 x AOV0
      conversion effect = S1 x (CR1 - CR0) x AOV0
      basket effect     = S1 x CR1 x (AOV1 - AOV0)
    """
    _check_week(week)
    prev = _previous_week(week)
    if not prev:
        return {"week_start": week, "error": "No previous week to compare with."}
    c = WEEKLY[WEEKLY.week_start == week].iloc[0]
    p = WEEKLY[WEEKLY.week_start == prev].iloc[0]
    if not p.orders or not c.orders:
        return {"week_start": week, "error": "A week with zero orders cannot be bridged."}
    s0, s1 = p.sessions, c.sessions
    cr0, cr1 = p.orders / p.sessions, c.orders / c.sessions
    aov0, aov1 = p.revenue_usd / p.orders, c.revenue_usd / c.orders
    traffic = (s1 - s0) * cr0 * aov0
    conversion = s1 * (cr1 - cr0) * aov0
    basket = s1 * cr1 * (aov1 - aov0)
    return {
        "week_start": week,
        "previous_week_start": prev,
        "previous_revenue_usd": round(float(p.revenue_usd), 2),
        "traffic_effect_usd": round(float(traffic), 2),
        "conversion_effect_usd": round(float(conversion), 2),
        "basket_effect_usd": round(float(basket), 2),
        "revenue_usd": round(float(c.revenue_usd), 2),
        "total_change_usd": round(float(c.revenue_usd - p.revenue_usd), 2),
        "biggest_driver": max(
            [("traffic", traffic), ("conversion", conversion), ("basket size", basket)],
            key=lambda x: abs(x[1]),
        )[0],
    }


# ---------------------------------------------------------------------------
# Tool 4: where it happened (country or device)
# ---------------------------------------------------------------------------

def get_breakdown(week: str, dimension: str = "country", top_n: int = 5) -> dict:
    """Revenue by country or device this week vs last week, biggest movers first."""
    _check_week(week)
    if dimension not in ("country", "device"):
        raise ValueError("dimension must be 'country' or 'device'")
    prev = _previous_week(week)
    df = BY_COUNTRY_DEVICE[BY_COUNTRY_DEVICE.week_start.isin([week, prev])]
    pivot = df.pivot_table(index=dimension, columns="week_start", values="revenue_usd",
                           aggfunc="sum", fill_value=0)
    pivot["revenue_usd"] = pivot.get(week, 0)
    pivot["previous_revenue_usd"] = pivot.get(prev, 0) if prev else 0
    pivot["change_usd"] = pivot["revenue_usd"] - pivot["previous_revenue_usd"]
    total = pivot["revenue_usd"].sum()
    total_change = pivot["change_usd"].sum()
    pivot["share_of_revenue_pct"] = (pivot["revenue_usd"] / total * 100).round(1) if total else 0
    pivot["share_of_change_pct"] = (pivot["change_usd"] / total_change * 100).round(1) if total_change else None
    movers = pivot.reindex(pivot["change_usd"].abs().sort_values(ascending=False).index).head(top_n)
    rows = [
        {dimension: idx,
         "revenue_usd": round(float(r.revenue_usd), 2),
         "previous_revenue_usd": round(float(r.previous_revenue_usd), 2),
         "change_usd": round(float(r.change_usd), 2),
         "share_of_revenue_pct": float(r.share_of_revenue_pct),
         "share_of_change_pct": None if pd.isna(r.share_of_change_pct) else float(r.share_of_change_pct)}
        for idx, r in movers.iterrows()
    ]
    return {"week_start": week, "previous_week_start": prev, "dimension": dimension, "top_movers": rows,
            "note": "Country and device totals can differ slightly from the weekly total, because an order is "
                    "counted once per country/device group."}


# ---------------------------------------------------------------------------
# Tool 5: what sold (categories)
# ---------------------------------------------------------------------------

def get_category_performance(week: str, top_n: int = 6) -> dict:
    """Revenue and units by product category vs last week."""
    _check_week(week)
    prev = _previous_week(week)
    df = CATEGORIES[CATEGORIES.week_start.isin([week, prev])]
    rev = df.pivot_table(index="category", columns="week_start", values="item_revenue_usd",
                         aggfunc="sum", fill_value=0)
    cur = rev.get(week, 0)
    old = rev.get(prev, 0) if prev else 0
    table = pd.DataFrame({"revenue_usd": cur, "previous_revenue_usd": old})
    table["change_usd"] = table.revenue_usd - table.previous_revenue_usd
    table = table.sort_values("revenue_usd", ascending=False).head(top_n)
    rows = [{"category": c,
             "revenue_usd": round(float(r.revenue_usd), 2),
             "change_usd": round(float(r.change_usd), 2),
             "change_pct": _pct_change(r.revenue_usd, r.previous_revenue_usd)}
            for c, r in table.iterrows()]
    return {"week_start": week, "previous_week_start": prev, "categories": rows}


# ---------------------------------------------------------------------------
# Tool 6: basket (why order value moved)
# ---------------------------------------------------------------------------

def get_basket_metrics(week: str) -> dict:
    """
    AOV = price per item x items per order. Shows which of the two moved.
    """
    _check_week(week)
    prev = _previous_week(week)

    def calc(w: str) -> dict:
        units = CATEGORIES.loc[CATEGORIES.week_start == w, "units"].sum()
        revenue = CATEGORIES.loc[CATEGORIES.week_start == w, "item_revenue_usd"].sum()
        orders = WEEKLY.loc[WEEKLY.week_start == w, "orders"].iloc[0]
        return {
            "units": int(units),
            "orders": int(orders),
            "items_per_order": round(float(units / orders), 2) if orders else None,
            "price_per_item_usd": round(float(revenue / units), 2) if units else None,
        }

    out = {"week_start": week, "current": calc(week)}
    if prev:
        out["previous_week_start"] = prev
        out["previous"] = calc(prev)
        c, p = out["current"], out["previous"]
        if c["items_per_order"] and p["items_per_order"]:
            out["change_pct"] = {
                "items_per_order": _pct_change(c["items_per_order"], p["items_per_order"]),
                "price_per_item_usd": _pct_change(c["price_per_item_usd"], p["price_per_item_usd"]),
            }
    return out


# ---------------------------------------------------------------------------
# Tool 7: customer journey (funnel)
# ---------------------------------------------------------------------------

def get_funnel(week: str) -> dict:
    """Sessions reaching each step: view product -> add to basket -> checkout -> purchase."""
    _check_week(week)
    prev = _previous_week(week)

    def calc(w: str) -> dict:
        df = FUNNEL[FUNNEL.week_start == w]
        t = df[["sessions", "viewed_product", "added_to_basket", "started_checkout", "purchased"]].sum()
        by_device = {
            r.device: {"sessions": int(r.sessions),
                       "purchase_rate_pct": round(float(r.purchased / r.sessions) * 100, 2)}
            for r in df.itertuples()
        }
        return {
            "sessions": int(t.sessions),
            "viewed_product": int(t.viewed_product),
            "added_to_basket": int(t.added_to_basket),
            "started_checkout": int(t.started_checkout),
            "purchased": int(t.purchased),
            "view_rate_pct": round(float(t.viewed_product / t.sessions) * 100, 1),
            "checkout_rate_pct": round(float(t.started_checkout / t.sessions) * 100, 1),
            "purchase_rate_pct": round(float(t.purchased / t.sessions) * 100, 2),
            "checkout_to_purchase_pct": round(float(t.purchased / t.started_checkout) * 100, 1) if t.started_checkout else None,
            "by_device": by_device,
        }

    out = {"week_start": week, "current": calc(week),
           "note": "'purchased' counts sessions with a purchase, so it is slightly lower than orders."}
    if prev:
        out["previous_week_start"] = prev
        out["previous"] = calc(prev)
    return out


# ---------------------------------------------------------------------------
# Tool 8: product add-to-basket rates (whole period)
# ---------------------------------------------------------------------------

def get_product_signals(top_n: int = 5) -> dict:
    """Most-viewed products with the lowest and highest add-to-basket rates (whole period)."""
    df = PRODUCTS.sort_values("product_views", ascending=False).head(40)
    cols = ["product", "category", "product_views", "add_to_bag_pct"]
    return {
        "period": "2020-11-01 to 2021-01-31",
        "lowest_add_to_bag": df.nsmallest(top_n, "add_to_bag_pct")[cols].to_dict("records"),
        "highest_add_to_bag": df.nlargest(top_n, "add_to_bag_pct")[cols].to_dict("records"),
        "note": "Product views cannot be matched to purchases in this anonymised data, "
                "so add-to-bag rate is the product-level signal.",
    }


# ---------------------------------------------------------------------------
# Tool 9: data quality checks
# ---------------------------------------------------------------------------

def check_data_quality(week: str) -> dict:
    """Flags problems that would make the week's numbers unreliable."""
    _check_week(week)
    flags = []
    median_sessions = WEEKLY.sessions.median()
    for w, label in ((week, "this week"), (_previous_week(week), "the previous week")):
        if not w:
            continue
        row = WEEKLY[WEEKLY.week_start == w].iloc[0]
        f = FUNNEL[FUNNEL.week_start == w]
        if row.sessions < 0.3 * median_sessions:
            flags.append(f"Partial week: {label} ({w}) has far fewer sessions than usual.")
        if row.orders < 10 and row.revenue_usd > 1000:
            flags.append(f"Missing order IDs: {label} ({w}) shows {int(row.orders)} order(s) for "
                         f"${row.revenue_usd:,.0f} of revenue, so conversion and AOV are unreliable.")
        if f.added_to_basket.sum() == 0:
            flags.append(f"Add-to-basket is not tracked in {label} ({w}).")
        elif f.started_checkout.sum() > f.added_to_basket.sum():
            flags.append(f"More checkouts than add-to-baskets in {label} ({w}): add-to-basket is under-tracked, "
                         f"so use checkout and purchase for funnel rates.")
    return {"week_start": week, "reliable": not any(s.startswith(("Partial", "Missing")) for s in flags),
            "flags": flags or ["No data-quality issues found."]}


# ---------------------------------------------------------------------------
# Tool 10: verify a draft (every number must come from the data)
# ---------------------------------------------------------------------------

_NUMBER = re.compile(r"(?<![\w.])[-+−]?\$?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?\s?[km%]?(?![\w])", re.IGNORECASE)
_DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b|\b\d{1,2}\s(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\b"
                   r"|\b(?:19|20)\d{2}\b", re.IGNORECASE)


def _collect_numbers(obj, out: list[tuple[str, float]], key: str = "") -> None:
    """Collects (field name, value) pairs from a tool result, e.g. ("revenue_usd", 47897.0)."""
    if isinstance(obj, bool):
        return
    if isinstance(obj, (int, float)):
        out.append((key, float(obj)))
    elif isinstance(obj, dict):
        for k, v in obj.items():
            _collect_numbers(v, out, f"{key}.{k}" if key else str(k))
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            _collect_numbers(v, out, key)


def _kind(field: str) -> str:
    """What a number measures: a percentage, a dollar amount, or a count."""
    if "pct" in field or field.endswith("_pts"):
        return "pct"
    if "usd" in field:
        return "usd"
    return "count"


def facts_for_week(week: str) -> list[tuple[str, float]]:
    """Every number any tool can return for this week (the 'source of truth'), with its kind."""
    pairs: list[tuple[str, float]] = []
    for fn in (get_weekly_kpis, get_revenue_bridge, get_basket_metrics, get_funnel):
        _collect_numbers(fn(week), pairs)
    _collect_numbers(get_category_performance(week, top_n=100), pairs)
    for dim in ("country", "device"):
        _collect_numbers(get_breakdown(week, dim, top_n=50), pairs)
    _collect_numbers(get_product_signals(), pairs)
    # conversion change is reported in points (e.g. +0.45 pts) - treat as a percentage too
    return [(_kind(k), v) for k, v in pairs]


def _round_half_up(x: float, decimals: int) -> float:
    q = 10 ** decimals
    return math.floor(abs(x) * q + 0.5) / q


def _matches(value: float, decimals: int, scale: int, kind: str, facts: list[tuple[str, float]]) -> bool:
    for fact_kind, f in facts:
        if kind != "any" and fact_kind != kind:
            continue
        if _round_half_up(f / scale, decimals) == round(value, decimals):
            return True
    return False


def verify_draft(text: str, week: str) -> dict:
    """
    Checks every number in a draft against the numbers the tools produce.
    Dates, years and small whole numbers (counts like "3 actions") are skipped.
    """
    _check_week(week)
    facts = facts_for_week(week)
    cleaned = _DATE.sub(" ", text)
    checked, unverified = 0, []
    for m in _NUMBER.finditer(cleaned):
        raw = m.group(0).strip()
        unit = raw[-1].lower() if raw[-1].lower() in "km%" else ""
        digits = raw.replace("$", "").replace(",", "").replace("−", "-").rstrip("kmKM%").strip()
        try:
            value = abs(float(digits))
        except ValueError:
            continue
        decimals = len(digits.split(".")[1]) if "." in digits else 0
        if unit == "" and decimals == 0 and value < 10:
            continue  # small counts in prose
        checked += 1
        scale = 1000 if unit == "k" else 1_000_000 if unit == "m" else 1
        kind = "pct" if unit == "%" else "usd" if "$" in raw else "any"
        if not _matches(value, decimals, scale, kind, facts):
            unverified.append(raw)
    return {"numbers_checked": checked, "unverified": unverified, "passed": not unverified}
