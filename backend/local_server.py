import asyncio
import json
import sys
import time
import urllib.request
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from shared.cedar_guard import authorize_action, load_policy_text
from shared.fog_solver import evaluate_itinerary_with_counterfactuals
from shared.metar_parser import classify_lvp_regime, normalize_metar_record
from shared.rail_timetable import AIRPORT_INFO
from shared.forecast_7day import get_7day_forecast, get_airports_for_day
from shared.strands_agent import generate_contingency_brief, parse_natural_itinerary

DATA_DIR = ROOT / "data"
REPLAY_PATH = DATA_DIR / "replay_metar_2026_12_17.json"
CACHE_PATH = DATA_DIR / "latest_weather_cache.json"
USER_AGENT = "ClearLeg-WinterHacks/1.0 (+https://github.com/clearleg)"

AIRPORTS = list(AIRPORT_INFO.keys())
RAIL_NODES = {
    "NDLS": (28.6429, 77.2191),
    "UMB": (30.3398, 76.8276),
    "CDG": (30.7016, 76.8220),
    "LKO": (26.8318, 80.9191),
    "CNB": (26.4539, 80.3510),
    "JP": (26.9196, 75.7878),
}

app = FastAPI(title="ClearLeg API (AWS Strands + Cedar + SAM Architecture)")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

WEATHER_CACHE: Dict[str, Any] = {"fetchedAt": 0, "airports": {}, "corridors": {}, "source": "cold"}
WATCHDOG_TRIPS: Dict[str, Dict[str, Any]] = {}
WATCHDOG_LOCKS: Dict[str, asyncio.Lock] = {}


def _fetch_json(url: str, timeout: int = 10) -> Any:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        if resp.status == 204:
            return []
        return json.loads(resp.read().decode("utf-8"))


def _get_live_weather(force_refresh: bool = False) -> Dict[str, Any]:
    now = int(time.time())
    if not force_refresh and WEATHER_CACHE["airports"] and (now - WEATHER_CACHE["fetchedAt"] < 900):
        return WEATHER_CACHE

    try:
        metar_url = (
            f"https://aviationweather.gov/api/data/metar"
            f"?ids={','.join(AIRPORTS)}&format=json&taf=true"
        )
        records = _fetch_json(metar_url)
        airports: Dict[str, Any] = {}
        for rec in records:
            norm = normalize_metar_record(rec, now_epoch=now)
            icao = norm["icao"]
            if icao:
                norm["meta"] = AIRPORT_INFO.get(icao, {})
                airports[icao] = norm

        corridors: Dict[str, Any] = {}
        for code, (lat, lon) in RAIL_NODES.items():
            try:
                om_url = (
                    f"https://api.open-meteo.com/v1/forecast"
                    f"?latitude={lat}&longitude={lon}"
                    f"&hourly=temperature_2m,dew_point_2m,visibility,wind_speed_10m"
                    f"&forecast_days=1&timezone=Asia/Kolkata"
                )
                om = _fetch_json(om_url, timeout=6).get("hourly", {})
                corridors[code] = {
                    "station": code,
                    "times": om.get("time", [])[:24],
                    "visibilityM": om.get("visibility", [])[:24],
                    "tempC": om.get("temperature_2m", [])[:24],
                    "dewPointC": om.get("dew_point_2m", [])[:24],
                }
            except Exception:
                continue

        WEATHER_CACHE.update({
            "fetchedAt": now,
            "airports": airports,
            "corridors": corridors,
            "source": "live-noaa-openmeteo",
        })
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        CACHE_PATH.write_text(json.dumps(WEATHER_CACHE), encoding="utf-8")
        return WEATHER_CACHE
    except Exception:
        if CACHE_PATH.exists():
            cached = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
            cached["source"] = "disk-fallback-snapshot"
            return cached
        raise


def _get_replay_weather() -> Dict[str, Any]:
    if not REPLAY_PATH.exists():
        return {"available": False, "airports": {}, "vidpTimeline": []}

    raw_records = json.loads(REPLAY_PATH.read_text(encoding="utf-8"))
    worst_by_icao: Dict[str, Any] = {}
    vidp_timeline: List[Dict[str, Any]] = []

    for rec in raw_records:
        obs_epoch = int(rec.get("obsTime") or time.time())
        norm = normalize_metar_record(rec, now_epoch=obs_epoch + 600)
        icao = norm["icao"]
        if not icao:
            continue
        norm["meta"] = AIRPORT_INFO.get(icao, {})
        prev = worst_by_icao.get(icao)
        if prev is None or (norm["severity"] > prev["severity"]):
            worst_by_icao[icao] = norm
        if icao == "VIDP":
            vidp_timeline.append({
                "reportTime": norm["reportTime"],
                "obsTime": norm["obsTime"],
                "effectiveVisibilityMeters": norm["effectiveVisibilityMeters"],
                "dewSpreadC": norm["dewSpreadC"],
                "regime": norm["regime"],
                "severity": norm["severity"],
                "rawMetar": norm["rawMetar"],
            })

    vidp_timeline.sort(key=lambda x: x["obsTime"])
    for clear_icao in ("VOGO", "VOHS", "VABB", "VOBL"):
        worst_by_icao.setdefault(clear_icao, {
            "icao": clear_icao,
            "effectiveVisibilityMeters": 8000,
            "severity": 0.05,
            "stalenessMinutes": 10,
            "regime": "CLEAR",
            "label": "Normal Operations",
            "meta": AIRPORT_INFO.get(clear_icao, {}),
        })

    return {
        "available": True,
        "label": "Dec 17–18, 2026 Archived North India Fog Wave (NOAA AviationWeather)",
        "totalRecords": len(raw_records),
        "airports": worst_by_icao,
        "vidpTimeline": vidp_timeline,
    }


class ParseReq(BaseModel):
    text: str


class EvaluateReq(BaseModel):
    dayOffset: int = 0
    hasNextStop: bool = True
    originIcao: str = "VOGO"
    hubIcao: str = "VIDP"
    leg1Mode: str = "FLIGHT"
    leg2Mode: str = "TRAIN"
    hubStation: str = "NDLS"
    destStation: str = "UMB"
    leg1ArrTime: str = "06:40"
    leg2DepTime: str = "08:25"
    transferType: str = "FLIGHT_TO_TRAIN_DEL_NDLS"
    knownLeg1DelayMin: int = 0
    knownLeg2DelayMin: int = 0
    minutesToBackupCutoff: int = 110
    switchCostInr: int = 1200
    missCostInr: int = 6500
    replayMode: bool = False
    overrideHubVisibilityM: Optional[int] = None
    simulateStaleMinutes: Optional[int] = None
    simulateAlertAlreadySent: bool = False
    includeBrief: bool = True


class WatchdogStartReq(EvaluateReq):
    pollIntervalSeconds: int = 6
    remainingChecks: int = 3


@app.get("/health")
def health():
    return {"status": "ok", "runtime": "local-strands-cedar", "samTemplate": "template.yaml"}


@app.get("/fog-status")
def fog_status(refresh: bool = False):
    return _get_live_weather(force_refresh=refresh)


@app.get("/replay/2026-12-17")
def replay_dec17():
    return _get_replay_weather()


@app.get("/cedar/policy")
def get_cedar_policy():
    return {"file": "policies/clearleg.cedar", "policyText": load_policy_text()}


@app.post("/parse-itinerary")
def parse_itinerary(req: ParseReq):
    if not req.text.strip():
        raise HTTPException(status_code=400, detail="Provide non-empty text.")
    return parse_natural_itinerary(req.text.strip())


def _run_full_eval(payload: Dict[str, Any], trip_id: str = "ACTIVE-TRIP") -> Dict[str, Any]:
    replay_mode = bool(payload.get("replayMode", False))
    wx_bundle = _get_replay_weather() if replay_mode else _get_live_weather()
    airports_wx = {k: dict(v) for k, v in wx_bundle.get("airports", {}).items()}
    day_offset = max(0, min(6, int(payload.get("dayOffset", 0) or 0)))
    forecast_meta = None
    if not payload.get("replayMode"):
        try:
            arr_hour = int(str(payload.get("leg1ArrTime", "06:40")).split(":")[0])
        except Exception:
            arr_hour = 6
        fc_airports, forecast_meta = get_airports_for_day(day_offset, arr_hour)
        if day_offset == 0:
            for _k, _v in fc_airports.items():
                if _k not in airports_wx:
                    airports_wx[_k] = _v
        elif fc_airports:
            airports_wx = fc_airports
    hub = payload.get("hubIcao", "VIDP").upper()

    if payload.get("overrideHubVisibilityM") is not None:
        vis_m = int(payload["overrideHubVisibilityM"])
        reg_info = classify_lvp_regime(vis_m, 0.5 if vis_m < 500 else 4.0, vis_m < 500)
        base = dict(airports_wx.get(hub, {"icao": hub, "stalenessMinutes": 10}))
        base.update({"effectiveVisibilityMeters": vis_m, "visibilityMeters": vis_m, **reg_info})
        airports_wx[hub] = base

    if payload.get("simulateStaleMinutes") is not None and hub in airports_wx:
        airports_wx[hub]["stalenessMinutes"] = int(payload["simulateStaleMinutes"])

    result = evaluate_itinerary_with_counterfactuals(payload, airports_wx)
    if forecast_meta is not None:
        result["forecastMeta"] = forecast_meta
    reg = result["regretDecision"]
    sim = result["simulation"]

    cedar_audit = authorize_action(
        action="trigger_switch_alert",
        trip_id=trip_id,
        p_miss_pct=sim["pMissPct"],
        net_savings_inr=reg["netSavingsSwitchingNowInr"],
        staleness_minutes=reg["stalenessMinutes"],
        minutes_to_backup_cutoff=reg["minutesToBackupCutoff"],
        alert_already_sent=bool(payload.get("simulateAlertAlreadySent", False)),
    )
    result["cedarAudit"] = cedar_audit
    result["dataMode"] = "historical-replay" if replay_mode else ("open-meteo-7day" if day_offset > 0 else wx_bundle.get("source", "live"))
    return result


@app.post("/evaluate")
def evaluate(req: EvaluateReq):
    payload = req.model_dump()
    result = _run_full_eval(payload)
    if req.includeBrief:
        result["aiBrief"] = generate_contingency_brief(result, result["cedarAudit"])
    return result


async def _run_watchdog_loop(trip_id: str):
    trip = WATCHDOG_TRIPS[trip_id]
    lock = WATCHDOG_LOCKS[trip_id]
    total = trip["remainingChecks"]
    interval = trip["pollIntervalSeconds"]

    for step in range(1, total + 1):
        async with lock:
            already_sent = trip["alertSentAt"] is not None
            payload = dict(trip["itinerary"])
            payload["simulateAlertAlreadySent"] = already_sent
            res = _run_full_eval(payload, trip_id=trip_id)
            cedar = res["cedarAudit"]
            sim = res["simulation"]
            reg = res["regretDecision"]

            notified = False
            if reg["decision"] == "SWITCH_NOW" and cedar["allowed"] and not already_sent:
                trip["alertSentAt"] = int(time.time())
                notified = True

            trip["checks"].append({
                "step": step,
                "checkedAt": int(time.time()),
                "decision": reg["decision"],
                "pMissPct": sim["pMissPct"],
                "cedarDecision": cedar["decision"],
                "cedarSummary": cedar["summary"],
                "alertDispatched": notified,
            })
            trip["lastDecision"] = reg["decision"]
            trip["lastCedarDecision"] = cedar["decision"]

        if step < total:
            await asyncio.sleep(interval)

    trip["executionStatus"] = "SUCCEEDED"


@app.post("/watchdog/start")
async def start_watchdog(req: WatchdogStartReq):
    trip_id = f"CL-{uuid.uuid4().hex[:8].upper()}"
    WATCHDOG_TRIPS[trip_id] = {
        "tripId": trip_id,
        "createdAt": int(time.time()),
        "executionStatus": "RUNNING",
        "alertSentAt": None,
        "pollIntervalSeconds": max(2, min(30, req.pollIntervalSeconds)),
        "remainingChecks": max(1, min(5, req.remainingChecks)),
        "itinerary": req.model_dump(),
        "checks": [],
    }
    WATCHDOG_LOCKS[trip_id] = asyncio.Lock()
    asyncio.create_task(_run_watchdog_loop(trip_id))
    return {"tripId": trip_id, "executionStatus": "RUNNING"}


@app.get("/watchdog/{trip_id}")
def get_watchdog(trip_id: str):
    trip = WATCHDOG_TRIPS.get(trip_id)
    if not trip:
        raise HTTPException(status_code=404, detail=f"Trip {trip_id} not found")
    return trip

@app.get("/forecast-7day")
def forecast_7day(hour: int = 6, refresh: bool = False):
    return get_7day_forecast(hour=hour, force_refresh=refresh)
