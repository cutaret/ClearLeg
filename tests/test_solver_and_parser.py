import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from shared.metar_parser import normalize_metar_record
from shared.fog_solver import evaluate_itinerary_with_counterfactuals


def test_metar_0000_censored_and_rvr():
    rec = {
        "icaoId": "VIDP",
        "obsTime": 1765936200,
        "temp": 7,
        "dewp": 7,
        "wspd": 2,
        "visib": 0.03,
        "rawOb": "METAR VIDP 170130Z 00000KT 0000 R28/0075N R29L/0100U FG VV001 07/07 Q1018",
        "rawTaf": "TAF VIDP 170000Z 1700/1806 00000KT 0150 FG TEMPO 1700/1705 0050 FG",
    }
    norm = normalize_metar_record(rec, now_epoch=1765937100)
    assert norm["censoredBelow50m"] is True
    assert norm["visibilityMeters"] == 40
    assert norm["minRvrMeters"] == 75
    assert norm["effectiveVisibilityMeters"] == 40
    assert norm["regime"] == "CAT_IIIB_SEVERE"
    assert norm["tafHasFog"] is True
    assert norm["stalenessMinutes"] == 15


def test_metar_string_visib_10_plus():
    rec = {
        "icaoId": "VOGO",
        "obsTime": 1765936200,
        "temp": 24,
        "dewp": 18,
        "visib": "10+",
        "rawOb": "METAR VOGO 170130Z 09006KT CAVOK 24/18 Q1012",
    }
    norm = normalize_metar_record(rec, now_epoch=1765936800)
    assert norm["effectiveVisibilityMeters"] == 10000
    assert norm["regime"] == "CLEAR"


def test_dense_fog_triggers_switch_now_and_clear_triggers_hold():
    fog_weather = {
        "VIDP": {"severity": 0.95, "stalenessMinutes": 10, "effectiveVisibilityMeters": 50, "label": "CAT-IIIB (<175m)"},
        "VOGO": {"severity": 0.05, "stalenessMinutes": 10, "effectiveVisibilityMeters": 10000, "label": "Normal"},
        "VOHS": {"severity": 0.05, "stalenessMinutes": 10, "effectiveVisibilityMeters": 8000, "label": "Normal"},
    }
    res_fog = evaluate_itinerary_with_counterfactuals(
        {"originIcao": "VOGO", "hubIcao": "VIDP", "leg1ArrTime": "06:40", "leg2DepTime": "08:25", "destStation": "UMB"},
        fog_weather,
    )
    assert res_fog["regretDecision"]["decision"] == "SWITCH_NOW"
    assert res_fog["simulation"]["pMissPct"] > 60.0
    assert len(res_fog["counterfactuals"]) >= 3

    clear_weather = {
        "VIDP": {"severity": 0.05, "stalenessMinutes": 10, "effectiveVisibilityMeters": 8000, "label": "Normal"},
        "VOGO": {"severity": 0.05, "stalenessMinutes": 10, "effectiveVisibilityMeters": 10000, "label": "Normal"},
    }
    res_clear = evaluate_itinerary_with_counterfactuals(
        {"originIcao": "VOGO", "hubIcao": "VIDP", "leg1ArrTime": "06:40", "leg2DepTime": "08:55", "destStation": "UMB"},
        clear_weather,
    )
    assert res_clear["regretDecision"]["decision"] == "HOLD"
    assert res_clear["simulation"]["pMissPct"] < 15.0
