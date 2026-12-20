import base64
import json
import os
import time
import uuid
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, List
import boto3
from boto3.dynamodb.conditions import Key
from shared.fog_solver import evaluate_itinerary_with_counterfactuals
from shared.metar_parser import normalize_metar_record
from shared.rail_timetable import AIRPORT_INFO
from shared.strands_agent import generate_contingency_brief, parse_natural_itinerary

ddb = boto3.resource("dynamodb")
s3 = boto3.client("s3")
sfn = boto3.client("stepfunctions")

table = ddb.Table(os.environ["TABLE_NAME"])
BUCKET = os.environ["SNAPSHOT_BUCKET"]
STATE_MACHINE_ARN = os.environ.get("STATE_MACHINE_ARN", "")

AIRPORTS = list(AIRPORT_INFO.keys())
CORRIDORS = ["NDLS", "UMB", "CDG", "LKO", "CNB", "JP"]
REPLAY_PATH = Path(__file__).resolve().parents[1] / "data" / "replay_metar_2026_12_17.json"


def _json_default(obj: Any) -> Any:
    if isinstance(obj, Decimal):
        return int(obj) if obj % 1 == 0 else float(obj)
    raise TypeError(f"Not JSON serializable: {type(obj)}")


def _to_ddb(obj: Any) -> Any:
    return json.loads(json.dumps(obj), parse_float=Decimal)


def _from_ddb(obj: Any) -> Any:
    if isinstance(obj, Decimal):
        return int(obj) if obj % 1 == 0 else float(obj)
    if isinstance(obj, dict):
        return {k: _from_ddb(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_from_ddb(v) for v in obj]
    return obj


def _response(status: int, body: Any) -> Dict[str, Any]:
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(body, default=_json_default),
    }


def _parse_body(event: Dict[str, Any]) -> Dict[str, Any]:
    raw = event.get("body") or "{}"
    if event.get("isBase64Encoded"):
        raw = base64.b64decode(raw).decode("utf-8")
    return json.loads(raw)


def _get_live_weather() -> Dict[str, Any]:
    airports: Dict[str, Any] = {}
    corridors: Dict[str, Any] = {}
    source = "dynamodb-cache"

    for icao in AIRPORTS:
        resp = table.get_item(Key={"PK": f"AIRPORT#{icao}", "SK": "LATEST"})
        if "Item" in resp:
            item = _from_ddb(resp["Item"])
            item["meta"] = AIRPORT_INFO.get(icao, {})
            airports[icao] = item

    for stn in CORRIDORS:
        resp = table.get_item(Key={"PK": f"CORRIDOR#{stn}", "SK": "LATEST"})
        if "Item" in resp:
            corridors[stn] = _from_ddb(resp["Item"])

    if not airports:
        try:
            obj = s3.get_object(Bucket=BUCKET, Key="snapshots/latest_weather.json")
            snap = json.loads(obj["Body"].read().decode("utf-8"))
            airports = snap.get("airports", {})
            corridors = snap.get("corridors", {})
            for icao, item in airports.items():
                item["meta"] = AIRPORT_INFO.get(icao, {})
            source = "s3-fallback-snapshot"
        except Exception:
            source = "empty"

    return {"source": source, "airports": airports, "corridors": corridors}


def _get_replay_weather() -> Dict[str, Any]:
    if not REPLAY_PATH.exists():
        return {"available": False, "airports": {}, "timeline": []}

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
    # Include VOGO/VOHS/VABB/VOBL baseline clear hubs for counterfactual routing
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


def lambda_handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    method = event.get("requestContext", {}).get("http", {}).get("method", "GET")
    path = event.get("rawPath", "/")

    if method == "GET" and path == "/health":
        return _response(200, {"status": "ok", "service": "clearleg-api", "region": os.environ.get("AWS_REGION", "ap-south-1")})

    if method == "GET" and path == "/fog-status":
        return _response(200, _get_live_weather())

    if method == "GET" and path == "/replay/2026-12-17":
        return _response(200, _get_replay_weather())

    if method == "POST" and path == "/parse-itinerary":
        body = _parse_body(event)
        text = (body.get("text") or "").strip()
        if not text:
            return _response(400, {"error": "Provide non-empty 'text' field."})
        return _response(200, parse_natural_itinerary(text))

    if method == "POST" and path == "/evaluate":
        body = _parse_body(event)
        replay_mode = bool(body.get("replayMode", False))
        wx_bundle = _get_replay_weather() if replay_mode else _get_live_weather()
        airports_wx = dict(wx_bundle.get("airports", {}))

        # Optional what-if visibility override for interactive fog stress-testing
        if body.get("overrideHubVisibilityM") is not None:
            hub = body.get("hubIcao", "VIDP").upper()
            vis_m = int(body["overrideHubVisibilityM"])
            from shared.metar_parser import classify_lvp_regime
            reg_info = classify_lvp_regime(vis_m, 0.5 if vis_m < 500 else 4.0, vis_m < 500)
            base = dict(airports_wx.get(hub, {"icao": hub, "stalenessMinutes": 10}))
            base.update({"effectiveVisibilityMeters": vis_m, "visibilityMeters": vis_m, **reg_info})
            airports_wx[hub] = base

        result = evaluate_itinerary_with_counterfactuals(body, airports_wx)
        if body.get("includeBrief", True):
            result["aiBrief"] = generate_contingency_brief(result)
        result["dataMode"] = "historical-replay" if replay_mode else wx_bundle.get("source", "live")
        return _response(200, result)

    if method == "POST" and path == "/watchdog/start":
        body = _parse_body(event)
        trip_id = f"CL-{uuid.uuid4().hex[:8].upper()}"
        now = int(time.time())
        poll_interval = max(10, min(900, int(body.get("pollIntervalSeconds", 15))))
        max_checks = max(1, min(6, int(body.get("remainingChecks", 2))))
        replay_mode = bool(body.get("replayMode", False))

        table.put_item(Item=_to_ddb({
            "PK": f"TRIP#{trip_id}",
            "SK": "STATE",
            "tripId": trip_id,
            "createdAt": now,
            "itinerary": body,
            "replayMode": replay_mode,
            "status": "RUNNING",
            "ttl": now + 86400 * 7,
        }))

        exec_resp = sfn.start_execution(
            stateMachineArn=STATE_MACHINE_ARN,
            name=f"{trip_id}-{now}",
            input=json.dumps({
                "tripId": trip_id,
                "itinerary": body,
                "replayMode": replay_mode,
                "pollIntervalSeconds": poll_interval,
                "remainingChecks": max_checks,
            }),
        )

        table.update_item(
            Key={"PK": f"TRIP#{trip_id}", "SK": "STATE"},
            UpdateExpression="SET executionArn = :arn",
            ExpressionAttributeValues={":arn": exec_resp["executionArn"]},
        )

        return _response(200, {
            "tripId": trip_id,
            "executionArn": exec_resp["executionArn"],
            "pollIntervalSeconds": poll_interval,
            "remainingChecks": max_checks,
        })

    if method == "GET" and path.startswith("/watchdog/"):
        trip_id = path.split("/watchdog/", 1)[1].strip("/")
        resp = table.query(KeyConditionExpression=Key("PK").eq(f"TRIP#{trip_id}"))
        items = [_from_ddb(i) for i in resp.get("Items", [])]
        state_item = next((i for i in items if i["SK"] == "STATE"), None)
        if not state_item:
            return _response(404, {"error": f"Trip {trip_id} not found"})
        checks = sorted([i for i in items if i["SK"].startswith("CHECK#")], key=lambda x: x["checkedAt"])
        exec_status = None
        if state_item.get("executionArn"):
            try:
                exec_status = sfn.describe_execution(executionArn=state_item["executionArn"])["status"]
            except Exception:
                exec_status = "UNKNOWN"
        return _response(200, {
            "trip": state_item,
            "executionStatus": exec_status,
            "checks": checks,
        })

    return _response(404, {"error": f"Route not found: {method} {path}"})
