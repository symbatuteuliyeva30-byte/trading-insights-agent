"""
report.py - the weekly trading report WITHOUT AI.

Writes a template-based commentary straight from the analytics functions,
so anyone can run the project with no API key. The AI agent writes a more
natural version of the same report and can answer follow-up questions.

Run it:  python report.py 2020-11-23
"""

import sys
from pathlib import Path

import analytics as a


def money(x: float, plus: bool = False) -> str:
    """$47,897 -> $47.9k ; -108.5 -> -$109 (rounds halves up, like the number checker)."""
    sign = "-" if x < 0 else ("+" if plus and x > 0 else "")
    if abs(x) >= 1000:
        return f"{sign}${a._round_half_up(x / 1000, 1):.1f}k"
    return f"{sign}${a._round_half_up(x, 0):,.0f}"


def signed(x: float) -> str:
    return f"+{x}" if x > 0 else f"{x}"


def build_report(week: str) -> str:
    q = a.check_data_quality(week)
    k = a.get_weekly_kpis(week)
    b = a.get_revenue_bridge(week)
    countries = a.get_breakdown(week, "country", top_n=3)["top_movers"]
    devices = a.get_breakdown(week, "device", top_n=3)["top_movers"]
    cats = sorted(a.get_category_performance(week, top_n=100)["categories"],
                  key=lambda c: abs(c["change_usd"]), reverse=True)[:3]
    basket = a.get_basket_metrics(week)
    funnel = a.get_funnel(week)["current"]

    lines = [f"# Weekly trading report: w/c {week}", ""]
    if not q["reliable"]:
        lines += ["**Data warning:** " + " ".join(q["flags"]), ""]
    if "error" in b:
        lines += [f"Revenue was {money(k['revenue_usd'])}. {b['error']}"]
        return "\n".join(lines)

    lines += [
        f"**Revenue {signed(k['change_pct']['revenue_usd'])}% to {money(k['revenue_usd'])}** "
        f"(from {money(k['previous']['revenue_usd'])}), mainly driven by **{b['biggest_driver']}**.",
        "",
        "## What drove it",
        f"- Traffic {money(b['traffic_effect_usd'], True)}, conversion {money(b['conversion_effect_usd'], True)}, "
        f"basket size {money(b['basket_effect_usd'], True)}. Conversion moved from "
        f"{k['previous']['conversion_pct']}% to {k['conversion_pct']}%; "
        f"average order value from ${k['previous']['aov_usd']} to ${k['aov_usd']}.",
        f"- Biggest market mover: {countries[0]['country']} ({money(countries[0]['change_usd'], True)}, "
        f"{countries[0]['share_of_revenue_pct']}% of revenue). Revenue share by device: "
        + ", ".join(f"{d['device']} {d['share_of_revenue_pct']}%" for d in devices) + ".",
        "- Biggest category changes: "
        + ", ".join(f"{c['category']} ({money(c['change_usd'], True)})" for c in cats) + ".",
    ]
    if "change_pct" in basket:
        lines.append(
            f"- Items per order {basket['previous']['items_per_order']} -> {basket['current']['items_per_order']}; "
            f"price per item ${basket['previous']['price_per_item_usd']} -> ${basket['current']['price_per_item_usd']}."
        )
    lines += [
        "",
        "## Customer journey",
        f"- {funnel['view_rate_pct']}% of sessions viewed a product; {funnel['checkout_rate_pct']}% started checkout; "
        f"{funnel['checkout_to_purchase_pct']}% of checkouts became a purchase.",
        "",
        "## Data notes",
    ] + [f"- {f}" for f in q["flags"]]
    return "\n".join(lines)


if __name__ == "__main__":
    week = sys.argv[1] if len(sys.argv) > 1 else "2020-11-23"
    report = build_report(week)
    out = Path(__file__).parent / "reports" / f"{week}.md"
    out.parent.mkdir(exist_ok=True)
    out.write_text(report + "\n")
    print(report)
    print("\nNumber check:", a.verify_draft(report, week))
