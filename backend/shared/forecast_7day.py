import json
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple
from shared.rail_timetable import AIRPORT_INFO
IST = timezone(timedelta(hours=5, minutes=30))
SEED_PATH = Path(__file__).resolve().parents[2] / "data" / "forecast_7day_seed.json"
# (latitude, longitude) for all 29 Indian airports
AIRPORT_COORDS: Dict[str, Tuple[float, float]] = {
    "VIDP": (28.5562, 77.1025),
    "VICG": (30.6735, 76.7885),
    "VIAR": (31.7094, 74.7973),
    "VILK": (26.7606, 80.8893),
    "VIJP": (26.8242, 75.8122),
    "VEBN": (25.4524, 82.8593),
    "VEPT": (25.5913, 85.0880),
    "VIKA": (26.4041, 80.4101),
    "VEAB": (25.4401, 81.7340),
    "VIAG": (27.1576, 77.9609),
    "VIDN": (30.1897, 78.1803),
    "VABB": (19.0896, 72.8656),
    "VOBL": (13.1986, 77.7066),
    "VOHS": (17.2403, 78.4299),
    "VECC": (22.6547, 88.4467),
    "VOMM": (12.9900, 80.1693),
    "VAPO": (18.5822, 73.9197),
    "VAAH": (23.0772, 72.6347),
    "VOGO": (15.3808, 73.8314),
    "VABP": (23.2875, 77.3374),
    "VAID": (22.7217, 75.8011),
    "VANP": (21.0922, 79.0472),
    "VISR": (33.9871, 74.7742),
    "VIJU": (32.6891, 74.8374),
    "VEGT": (26.1061, 91.5859),
    "VEBD": (26.6812, 88.3286),
    "VEBS": (20.2444, 85.8178),
    "VERC": (23.3143, 85.3217),
    "VOCI": (10.1520, 76.4019),
}
FORECAST_CACHE: Dict[str, Any] = {
    "fetchedAt": 0.0,
    "lastAttemptAt": 0.0,
    "rawByIcao": {},
    "isSeedFallback": False,
}
CACHE_TTL_SEC = 1800      # 30 minutes for live data
RETRY_COOLDOWN_SEC = 600  # 10 minutes before retrying after an upstream failure
def _load_seed_snapshot() -> Dict[str, Dict[str, Any]]:
    if not SEED_PATH.exists():
        return {}
    try:
        payload = json.loads(SEED_PATH.read_text(encoding="utf-8"))
        if isinstance(payload, dict) and isinstance(payload.get("rawByIcao"), dict):
            return payload["rawByIcao"]
    except Exception as exc:
        print(f"[forecast_7day] Failed reading seed snapshot: {exc}", file=sys.stderr)
    return {}
def _classify_visibility(vis_m: int) -> Tuple[float, str, str]:
    if vis_m < 175:
        return (0.92, "CAT_IIIB_SEVERE", f"Severe Fog ({vis_m}m forecast)")
    if vis_m < 350:
        return (0.76, "CAT_III_DENSE", f"Dense Fog ({vis_m}m forecast)")
    if vis_m < 550:
        return (0.56, "CAT_II_FOG", f"Moderate Fog ({vis_m}m forecast)")
    if vis_m < 900:
        return (0.38, "LVP_ACTIVE", f"Low Visibility ({vis_m}m forecast)")
    if vis_m < 2000:
        return (0.20, "MIST_WATCH", f"Mist / Haze ({vis_m}m forecast)")
    return (0.05, "NORMAL", f"Clear ({vis_m / 1000:.1f}km forecast)")
def _horizon_meta(day_offset: int, date_iso: str) -> Dict[str, Any]:
    if day_offset <= 0:
        return {
            "dayOffset": 0,
            "date": date_iso,
            "horizonLabel": "Today \u00b7 Live + Hourly",
            "confidence": "High",
            "confidenceNote": "Live NOAA METAR observations with Open-Meteo hourly fill.",
        }
    if day_offset == 1:
        return {
            "dayOffset": 1,
            "date": date_iso,
            "horizonLabel": "Tomorrow (24\u201330h Forecast)",
            "confidence": "High",
            "confidenceNote": "Short-range Open-Meteo hourly visibility & dew-point spread.",
        }
    if day_offset <= 4:
        return {
            "dayOffset": day_offset,
            "date": date_iso,
            "horizonLabel": f"+{day_offset} Days Forecast",
            "confidence": "Moderate",
            "confidenceNote": "Multi-day inversion & fog regime forecast; re-check 24h before travel.",
        }
    return {
        "dayOffset": day_offset,
        "date": date_iso,
        "horizonLabel": f"+{day_offset} Days Early Outlook",
        "confidence": "Early Outlook",
        "confidenceNote": "Extended planning outlook \u2014 enable Trip Watch for an automatic alert if fog locks in.",
    }
def _fetch_open_meteo_raw(force_refresh: bool = False) -> Dict[str, Dict[str, Any]]:
    now = time.time()
    if not force_refresh and FORECAST_CACHE["rawByIcao"]:
        if not FORECAST_CACHE["isSeedFallback"] and (now - FORECAST_CACHE["fetchedAt"]) < CACHE_TTL_SEC:
            return FORECAST_CACHE["rawByIcao"]
        if FORECAST_CACHE["isSeedFallback"] and (now - FORECAST_CACHE["lastAttemptAt"]) < RETRY_COOLDOWN_SEC:
            return FORECAST_CACHE["rawByIcao"]
    FORECAST_CACHE["lastAttemptAt"] = now
    icaos = list(AIRPORT_COORDS.keys())
    lats = ",".join(f"{AIRPORT_COORDS[k][0]:.4f}" for k in icaos)
    lons = ",".join(f"{AIRPORT_COORDS[k][1]:.4f}" for k in icaos)
    params = urllib.parse.urlencode({
        "latitude": lats,
        "longitude": lons,
        "hourly": "visibility,temperature_2m,dew_point_2m,wind_speed_10m,weather_code",
        "forecast_days": 7,
        "timezone": "Asia/Kolkata",
    })
    url = f"https://api.open-meteo.com/v1/forecast?{params}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "ClearLeg/1.0"})
        with urllib.request.urlopen(req, timeout=16) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        items = data if isinstance(data, list) else [data]
        by_icao: Dict[str, Dict[str, Any]] = {}
        for icao, item in zip(icaos, items):
            hourly = item.get("hourly", {})
            if hourly:
                by_icao[icao] = hourly
        if by_icao:
            FORECAST_CACHE["rawByIcao"] = by_icao
            FORECAST_CACHE["fetchedAt"] = now
            FORECAST_CACHE["isSeedFallback"] = False
            return by_icao
    except Exception as exc:
        print(f"[forecast_7day] Open-Meteo live fetch failed, using cached snapshot: {exc}", file=sys.stderr)
    if FORECAST_CACHE["rawByIcao"]:
        return FORECAST_CACHE["rawByIcao"]
    seed_data = _load_seed_snapshot()
    if seed_data:
        FORECAST_CACHE["rawByIcao"] = seed_data
        FORECAST_CACHE["fetchedAt"] = now
        FORECAST_CACHE["isSeedFallback"] = True
        return seed_data
    return {}
def _resolve_hour_index(hourly: Dict[str, List[Any]], fallback_idx: int, date_iso: str, hour: int) -> int:
    times = hourly.get("time") or []
    target_ts = f"{date_iso}T{hour:02d}:00"
    try:
        return times.index(target_ts)
    except ValueError:
        if times:
            return min(fallback_idx, len(times) - 1)
        return fallback_idx
def _normalize_hour_entry(
    icao: str,
    hourly: Dict[str, List[Any]],
    idx: int,
    day_offset: int,
    hour: int,
    date_iso: str,
) -> Dict[str, Any]:
    resolved_idx = _resolve_hour_index(hourly, idx, date_iso, hour)
    vis_list = hourly.get("visibility") or []
    temp_list = hourly.get("temperature_2m") or []
    dew_list = hourly.get("dew_point_2m") or []
    wind_list = hourly.get("wind_speed_10m") or []
    wmo_list = hourly.get("weather_code") or []
    raw_vis = vis_list[resolved_idx] if resolved_idx < len(vis_list) and vis_list[resolved_idx] is not None else 6000
    temp_c = temp_list[resolved_idx] if resolved_idx < len(temp_list) else None
    dew_c = dew_list[resolved_idx] if resolved_idx < len(dew_list) else None
    wind_kmh = wind_list[resolved_idx] if resolved_idx < len(wind_list) else None
    wmo = wmo_list[resolved_idx] if resolved_idx < len(wmo_list) else None
    eff_vis = int(round(float(raw_vis)))
    dew_spread = round(float(temp_c) - float(dew_c), 1) if (temp_c is not None and dew_c is not None) else None
    # Adjust coarse global visibility when explicit WMO fog code (45/48) or tight morning radiation-fog conditions occur
    if wmo in (45, 48):
        eff_vis = min(eff_vis, 300 if wmo == 48 else 450)
    elif 3 <= hour <= 9 and dew_spread is not None and wind_kmh is not None:
        if dew_spread <= 1.0 and float(wind_kmh) <= 6.0:
            eff_vis = min(eff_vis, 400)
        elif dew_spread <= 1.8 and float(wind_kmh) <= 8.0:
            eff_vis = min(eff_vis, 850)
    eff_vis = max(50, min(10000, eff_vis))
    sev, regime, label = _classify_visibility(eff_vis)
    hmeta = _horizon_meta(day_offset, date_iso)
    return {
        "icao": icao,
        "effectiveVisibilityMeters": eff_vis,
        "severity": sev,
        "regime": regime,
        "label": label,
        "tempC": round(float(temp_c), 1) if temp_c is not None else None,
        "dewPointC": round(float(dew_c), 1) if dew_c is not None else None,
        "dewSpreadC": dew_spread,
        "windKmh": round(float(wind_kmh), 1) if wind_kmh is not None else None,
        "wmoCode": wmo,
        "stalenessMinutes": 10,
        "source": "open-meteo-7day",
        "forecastDate": date_iso,
        "forecastHour": hour,
        "confidence": hmeta["confidence"],
        "meta": AIRPORT_INFO.get(icao, {}),
    }
def get_7day_forecast(hour: int = 6, force_refresh: bool = False) -> Dict[str, Any]:
    """Returns 7-day metadata + per-day normalized weather dicts for all 29 Indian airports at the chosen IST hour."""
    target_hour = max(0, min(23, int(hour)))
    raw_by_icao = _fetch_open_meteo_raw(force_refresh=force_refresh)
    now_ist = datetime.now(IST)
    days_meta: List[Dict[str, Any]] = []
    by_day: Dict[str, Dict[str, Dict[str, Any]]] = {}
    for d in range(7):
        dt = now_ist + timedelta(days=d)
        date_iso = dt.strftime("%Y-%m-%d")
        day_label = "Today" if d == 0 else ("Tomorrow" if d == 1 else dt.strftime("%a"))
        short_date = dt.strftime("%b %d")
        idx = d * 24 + target_hour
        day_airports: Dict[str, Dict[str, Any]] = {}
        fog_count = 0
        for icao in AIRPORT_COORDS:
            hourly = raw_by_icao.get(icao)
            if not hourly:
                continue
            norm = _normalize_hour_entry(icao, hourly, idx, d, target_hour, date_iso)
            day_airports[icao] = norm
            if norm["severity"] >= 0.35:
                fog_count += 1
        hmeta = _horizon_meta(d, date_iso)
        days_meta.append({
            "dayOffset": d,
            "date": date_iso,
            "dayLabel": day_label,
            "shortDate": short_date,
            "confidence": hmeta["confidence"],
            "horizonLabel": hmeta["horizonLabel"],
            "confidenceNote": hmeta["confidenceNote"],
            "fogHubCount": fog_count,
        })
        by_day[str(d)] = day_airports
    return {
        "source": "Open-Meteo Forecast API (CC BY 4.0)",
        "dataStatus": "cached-snapshot" if FORECAST_CACHE["isSeedFallback"] else "live",
        "timezone": "Asia/Kolkata",
        "hour": target_hour,
        "days": days_meta,
        "byDay": by_day,
    }
def get_airports_for_day(day_offset: int, hour: int = 6) -> Tuple[Dict[str, Dict[str, Any]], Dict[str, Any]]:
    d = max(0, min(6, int(day_offset)))
    bundle = get_7day_forecast(hour=hour)
    return bundle["byDay"].get(str(d), {}), bundle["days"][d]
