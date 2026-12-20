import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from shared.cedar_guard import authorize_action


def test_cedar_allows_fresh_dense_fog_switch():
    res = authorize_action(
        action="trigger_switch_alert",
        trip_id="CL-TEST1",
        p_miss_pct=78.5,
        net_savings_inr=4200,
        staleness_minutes=12,
        minutes_to_backup_cutoff=90,
        alert_already_sent=False,
    )
    assert res["allowed"] is True
    assert res["decision"] == "ALLOW"


def test_cedar_denies_stale_metar_even_at_high_risk():
    res = authorize_action(
        action="trigger_switch_alert",
        trip_id="CL-TEST2",
        p_miss_pct=92.0,
        net_savings_inr=5000,
        staleness_minutes=60,
        minutes_to_backup_cutoff=60,
        alert_already_sent=False,
    )
    assert res["allowed"] is False
    assert res["decision"] == "DENY"
    assert any("stale" in r for r in res["matchedRules"])


def test_cedar_denies_duplicate_alert():
    res = authorize_action(
        action="trigger_switch_alert",
        trip_id="CL-TEST3",
        p_miss_pct=85.0,
        net_savings_inr=4500,
        staleness_minutes=10,
        minutes_to_backup_cutoff=70,
        alert_already_sent=True,
    )
    assert res["allowed"] is False
    assert res["decision"] == "DENY"
    assert any("duplicate" in r for r in res["matchedRules"])
