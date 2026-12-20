import re
import time
from typing import Any, Dict, Optional

RVR_PATTERN = re.compile(r"\bR(\d{2}[LCR]?)/([MP]?)(\d{4})([UDN]?)\b")
METRIC_VIS_PATTERN = re.compile(
    r"\b(?:VRB|\d{3})\d{2,3}(?:G\d{2,3})?KT\s+(?:\d{3}V\d{3}\s+)?(\d{4})\b"
)
TAF_FOG_PATTERN = re.compile(r"\b(FG|FZFG|MIFG|BCFG|PRFG|BR)\b")


def parse_visibility_meters(raw_ob: str, json_visib: Any) -> Dict[str, Any]:
    """Prefer metric visibility from raw ICAO METAR; fall back to JSON statute miles."""
    censored_below_50m = False
    vis_meters: Optional[int] = None

    if raw_ob:
        if " CAVOK " in f" {raw_ob} ":
            vis_meters = 10000
        else:
            m = METRIC_VIS_PATTERN.search(raw_ob)
            if m:
                code = m.group(1)
                if code == "0000":
                    vis_meters = 40
                    censored_below_50m = True
                elif code == "9999":
                    vis_meters = 10000
                else:
                    vis_meters = int(code)

    if vis_meters is None and json_visib not in (None, ""):
        if isinstance(json_visib, (int, float)):
            vis_meters = int(round(float(json_visib) * 1609.34))
        elif isinstance(json_visib, str):
            cleaned = json_visib.strip().rstrip("+")
            try:
                vis_meters = int(round(float(cleaned) * 1609.34))
            except ValueError:
                vis_meters = None

    rvr_list = []
    for runway, mod, val, trend in RVR_PATTERN.findall(raw_ob or ""):
        rvr_list.append({
            "runway": runway,
            "meters": int(val),
            "modifier": mod or None,
            "trend": trend or None,
        })

    min_rvr = min((r["meters"] for r in rvr_list), default=None)
    candidates = [v for v in (vis_meters, min_rvr) if v is not None]
    effective_vis = min(candidates) if candidates else None

    return {
        "visibilityMeters": vis_meters,
        "minRvrMeters": min_rvr,
        "effectiveVisibilityMeters": effective_vis,
        "censoredBelow50m": censored_below_50m,
        "rvr": rvr_list,
    }


def classify_lvp_regime(
    effective_vis_m: Optional[int],
    dew_spread_c: Optional[float],
    taf_has_fog: bool = False,
) -> Dict[str, Any]:
    """Map effective visibility + dew-point depression to Indian LVP operational severity."""
    if effective_vis_m is None:
        return {"regime": "UNKNOWN", "severity": 0.25, "label": "Telemetry Missing"}
    if effective_vis_m < 175:
        return {"regime": "CAT_IIIB_SEVERE", "severity": 0.95, "label": "CAT-IIIB / Near-Zero Fog (<175m)"}
    if effective_vis_m < 350:
        return {"regime": "CAT_III", "severity": 0.80, "label": "CAT-III Dense Fog (175-350m)"}
    if effective_vis_m < 550:
        return {"regime": "CAT_II", "severity": 0.60, "label": "CAT-II Low Visibility (350-550m)"}
    if effective_vis_m < 800:
        return {"regime": "LVP_ACTIVE", "severity": 0.42, "label": "LVP Active / Shallow Fog (550-800m)"}
    if effective_vis_m < 1500 or (dew_spread_c is not None and dew_spread_c <= 1.5):
        sev = 0.28 if taf_has_fog else 0.20
        return {"regime": "MIST_WATCH", "severity": sev, "label": "Mist / Radiative Fog Risk"}
    return {"regime": "CLEAR", "severity": 0.05, "label": "Normal Operations"}


def normalize_metar_record(rec: Dict[str, Any], now_epoch: Optional[int] = None) -> Dict[str, Any]:
    now_epoch = now_epoch or int(time.time())
    raw_ob = rec.get("rawOb", "") or ""
    raw_taf = rec.get("rawTaf", "") or ""
    vis = parse_visibility_meters(raw_ob, rec.get("visib"))
    temp = rec.get("temp")
    dewp = rec.get("dewp")
    dew_spread = (
        round(float(temp) - float(dewp), 2)
        if (temp is not None and dewp is not None)
        else None
    )
    obs_time = int(rec["obsTime"]) if rec.get("obsTime") else now_epoch
    staleness_min = max(0, int((now_epoch - obs_time) / 60))
    taf_has_fog = bool(TAF_FOG_PATTERN.search(raw_taf))
    regime = classify_lvp_regime(vis["effectiveVisibilityMeters"], dew_spread, taf_has_fog)

    return {
        "icao": (rec.get("icaoId") or "").upper(),
        "obsTime": obs_time,
        "reportTime": rec.get("reportTime", ""),
        "stalenessMinutes": staleness_min,
        "tempC": temp,
        "dewPointC": dewp,
        "dewSpreadC": dew_spread,
        "windKt": rec.get("wspd"),
        "rawMetar": raw_ob,
        "rawTaf": raw_taf,
        "tafHasFog": taf_has_fog,
        "wxString": rec.get("wxString", "") or "",
        **vis,
        **regime,
    }
