"""Tests: the numbers must match the hand-checked peak-week analysis."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import analytics as a  # noqa: E402

PEAK = "2020-11-23"


def test_kpis_peak_week():
    k = a.get_weekly_kpis(PEAK)
    assert k["revenue_usd"] == 47897.0
    assert k["sessions"] == 27788
    assert k["conversion_pct"] == 1.92
    assert k["aov_usd"] == 89.69
    assert k["change_pct"]["revenue_usd"] == 25.5


def test_bridge_effects_add_up_to_total_change():
    b = a.get_revenue_bridge(PEAK)
    total = b["traffic_effect_usd"] + b["conversion_effect_usd"] + b["basket_effect_usd"]
    assert total == pytest.approx(b["total_change_usd"], abs=0.05)
    assert b["biggest_driver"] == "conversion"


def test_basket_explains_lower_order_value():
    m = a.get_basket_metrics(PEAK)
    assert m["current"]["items_per_order"] < m["previous"]["items_per_order"]
    assert m["current"]["price_per_item_usd"] > m["previous"]["price_per_item_usd"]


def test_us_drives_about_half_the_growth():
    rows = a.get_breakdown(PEAK, "country")["top_movers"]
    assert rows[0]["country"] == "United States"
    assert 45 < rows[0]["share_of_change_pct"] < 50


def test_data_quality_flags_early_november():
    q = a.check_data_quality("2020-11-09")
    assert q["reliable"] is False


def test_verify_accepts_true_numbers():
    text = "Revenue rose 26% to $47.9k. Conversion rose from 1.47% to 1.92%, adding $12.4k."
    assert a.verify_draft(text, PEAK)["passed"]


def test_verify_rejects_invented_numbers():
    result = a.verify_draft("Revenue rose 41% to $52.0k.", PEAK)
    assert not result["passed"]
    assert "$52.0k" in result["unverified"]


def test_unknown_week_is_rejected():
    with pytest.raises(ValueError):
        a.get_weekly_kpis("2019-01-01")
