import json
import os
import re
from pathlib import Path
def _load_local_env() -> None:
    env_path = Path(__file__).resolve().parents[2] / ".env"
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))

from typing import Any, Dict, List, Tuple
from shared.cedar_guard import authorize_action
from shared.rail_timetable import find_backup_trains

CITY_TO_ICAO = {
    "delhi": "VIDP", "del": "VIDP", "igi": "VIDP", "new delhi": "VIDP",
    "varanasi": "VEBN", "vns": "VEBN", "benares": "VEBN",
    "patna": "VEPT", "pat": "VEPT",
    "kanpur": "VIKA", "knu": "VIKA",
    "prayagraj": "VEAB", "allahabad": "VEAB", "ixd": "VEAB",
    "agra": "VIAG", "agr": "VIAG",
    "dehradun": "VIDN", "ded": "VIDN",
    "kolkata": "VECC", "ccu": "VECC", "calcutta": "VECC",
    "chennai": "VOMM", "maa": "VOMM",
    "pune": "VAPO", "pnq": "VAPO",
    "ahmedabad": "VAAH", "amd": "VAAH",
    "bhopal": "VABP", "bho": "VABP",
    "indore": "VAID", "idr": "VAID",
    "nagpur": "VANP", "nag": "VANP",
    "srinagar": "VISR", "sxr": "VISR",
    "jammu": "VIJU", "ixj": "VIJU",
    "guwahati": "VEGT", "gau": "VEGT",
    "bagdogra": "VEBD", "ixb": "VEBD", "siliguri": "VEBD",
    "bhubaneswar": "VEBS", "bbi": "VEBS",
    "ranchi": "VERC", "ixr": "VERC",
    "kochi": "VOCI", "cok": "VOCI", "cochin": "VOCI",

    "goa": "VOGO", "goi": "VOGO", "dabolim": "VOGO", "mopa": "VOGO",
    "chandigarh": "VICG", "ixc": "VICG",
    "amritsar": "VIAR", "atq": "VIAR",
    "lucknow": "VILK", "lko": "VILK",
    "jaipur": "VIJP", "jai": "VIJP",
    "mumbai": "VABB", "bom": "VABB",
    "hyderabad": "VOHS", "hyd": "VOHS",
    "bengaluru": "VOBL", "bangalore": "VOBL", "blr": "VOBL",
}

CITY_TO_STATION = {
    "ambala": "UMB", "umb": "UMB",
    "chandigarh": "CDG", "cdg": "CDG",
    "lucknow": "LKO", "lko": "LKO",
    "jaipur": "JP", "jp": "JP",
    "delhi": "NDLS", "ndls": "NDLS",
}


def _extract_json_block(text: str) -> Dict[str, Any]:
    match = re.search(r"\{[\s\S]*\}", text)
    if not match:
        raise ValueError("No JSON object found in model output")
    return json.loads(match.group(0))


def _build_strands_model():
    _load_local_env()
    api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if api_key:
        from strands.models.gemini import GeminiModel
        model_id = os.environ.get("GEMINI_MODEL_ID", "gemini-3.5-flash-lite")
        return GeminiModel(client_args={"api_key": api_key}, model_id=model_id), f"strands-gemini ({model_id})"

    if os.environ.get("AWS_ACCESS_KEY_ID"):
        from strands.models import BedrockModel
        model_id = os.environ.get("BEDROCK_MODEL_ID", "apac.amazon.nova-lite-v1:0")
        region = os.environ.get("AWS_REGION", "ap-south-1")
        return BedrockModel(model_id=model_id, region_name=region, temperature=0.1), f"strands-bedrock ({model_id})"

    return None, "deterministic-fallback"


def _deterministic_parse_itinerary(text: str) -> Dict[str, Any]:
    low = text.lower()
    times = re.findall(r"\b(\d{1,2}:\d{2})\s*(am|pm)?\b", low)
    parsed_times: List[str] = []
    for hhmm, ampm in times:
        h, m = map(int, hhmm.split(":"))
        if ampm == "pm" and h < 12:
            h += 12
        elif ampm == "am" and h == 12:
            h = 0
        parsed_times.append(f"{h:02d}:{m:02d}")

    found_icaos: List[str] = []
    for token, icao in sorted(CITY_TO_ICAO.items(), key=lambda x: -len(x[0])):
        if re.search(rf"\b{re.escape(token)}\b", low) and icao not in found_icaos:
            found_icaos.append(icao)

    dest_station = "UMB"
    for token, stn in CITY_TO_STATION.items():
        if token != "delhi" and re.search(rf"\b{re.escape(token)}\b", low):
            dest_station = stn
            break

    is_train_leg2 = any(
        w in low for w in ("train", "shatabdi", "vande bharat", "rajdhani", "ndls", "ambala", "irctc")
    )
    origin_icao = found_icaos[0] if len(found_icaos) >= 1 else "VOGO"
    hub_icao = "VIDP" if "VIDP" in found_icaos else (found_icaos[1] if len(found_icaos) >= 2 else "VIDP")
    if origin_icao == hub_icao:
        origin_icao = "VOGO"

    return {
        "originIcao": origin_icao,
        "hubIcao": hub_icao,
        "leg1Mode": "FLIGHT",
        "leg2Mode": "TRAIN" if is_train_leg2 else "FLIGHT",
        "hubStation": "NDLS",
        "destStation": dest_station,
        "leg1ArrTime": parsed_times[0] if len(parsed_times) >= 1 else "06:40",
        "leg2DepTime": parsed_times[1] if len(parsed_times) >= 2 else "08:25",
        "transferType": "FLIGHT_TO_TRAIN_DEL_NDLS" if is_train_leg2 else "FLIGHT_TO_FLIGHT_SAME_HUB",
    }


def parse_natural_itinerary(user_text: str) -> Dict[str, Any]:
    system_prompt = (
        "Extract a 2-leg Indian winter travel itinerary into strict JSON with keys: "
        "originIcao, hubIcao, leg1Mode (FLIGHT|TRAIN), leg2Mode (FLIGHT|TRAIN), "
        "hubStation (e.g. NDLS), destStation (UMB|CDG|LKO|JP), leg1ArrTime (HH:MM 24h IST), "
        "leg2DepTime (HH:MM 24h IST), transferType "
        "(FLIGHT_TO_TRAIN_DEL_NDLS|FLIGHT_TO_FLIGHT_SAME_HUB|TRAIN_TO_TRAIN_SAME_STATION). "
        "Use ICAO codes VIDP (Delhi), VOGO (Goa), VICG (Chandigarh), VIAR (Amritsar), "
        "VILK (Lucknow), VIJP (Jaipur), VABB (Mumbai), VOHS (Hyderabad), VOBL (Bengaluru). "
        "Return ONLY valid JSON."
    )
    try:
        model, engine = _build_strands_model()
        if model is not None:
            from strands import Agent
            agent = Agent(model=model, system_prompt=system_prompt, callback_handler=None)
            raw = str(agent(user_text))
            parsed = _extract_json_block(raw)
            parsed["parserEngine"] = engine
            return parsed
    except Exception:
        pass

    parsed = _deterministic_parse_itinerary(user_text)
    parsed["parserEngine"] = "deterministic-fallback"
    return parsed


def generate_contingency_brief(
    eval_result: Dict[str, Any],
    cedar_audit: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Runs a Strands Agent with real @tool calls (backup train lookup + Cedar policy verification)
    and captures a structured toolTrace for the UI and demo video.
    """
    reg = eval_result["regretDecision"]
    sim = eval_result["simulation"]
    hub = eval_result["hubWeather"]
    itin = eval_result["itinerary"]
    tool_trace: List[Dict[str, Any]] = []

    try:
        model, engine = _build_strands_model()
        if model is not None:
            from strands import Agent, tool

            @tool
            def lookup_backup_trains(origin_station: str, dest_station: str, after_hhmm: str) -> List[Dict]:
                """Look up scheduled North India winter trunk trains departing after after_hhmm (IST HH:MM)."""
                trains = find_backup_trains(origin_station, dest_station, after_hhmm)
                tool_trace.append({
                    "tool": "lookup_backup_trains",
                    "args": {"origin_station": origin_station, "dest_station": dest_station, "after_hhmm": after_hhmm},
                    "resultCount": len(trains),
                })
                return trains

            @tool
            def verify_cedar_switch_policy(trip_id: str) -> Dict[str, Any]:
                """Verify via AWS Cedar whether a SWITCH_NOW alert is authorized under current server telemetry."""
                check = authorize_action(
                    action="trigger_switch_alert",
                    trip_id=trip_id,
                    p_miss_pct=sim["pMissPct"],
                    net_savings_inr=reg["netSavingsSwitchingNowInr"],
                    staleness_minutes=reg["stalenessMinutes"],
                    minutes_to_backup_cutoff=reg["minutesToBackupCutoff"],
                    alert_already_sent=False,
                )
                tool_trace.append({
                    "tool": "verify_cedar_switch_policy",
                    "args": {"trip_id": trip_id},
                    "cedarDecision": check["decision"],
                    "matchedRules": check["matchedRules"],
                })
                return check

            system_prompt = (
                "You are ClearLeg, a concise winter fog travel advisor for India. "
                "First call verify_cedar_switch_policy for trip_id 'ACTIVE-TRIP'. "
                "If leg2Mode is TRAIN, also call lookup_backup_trains. "
                "Then write a crisp 3-sentence action brief grounded ONLY in the METAR, Monte Carlo probabilities, "
                "Cedar authorization decision, and verified backups. Never invent train or flight numbers. Under 75 words."
            )
            user_prompt = json.dumps({
                "decision": reg["decision"],
                "cedarPrecheck": cedar_audit["decision"],
                "pMissPct": sim["pMissPct"],
                "meanLeg1DelayMin": sim["meanLeg1DelayMin"],
                "itinerary": itin,
                "hubEffectiveVisM": hub.get("effectiveVisibilityMeters"),
                "hubRegime": hub.get("label"),
                "rawMetar": hub.get("rawMetar", ""),
                "regretReason": reg["reason"],
                "counterfactuals": eval_result["counterfactuals"][1:3],
            })

            agent = Agent(
                model=model,
                system_prompt=system_prompt,
                tools=[lookup_backup_trains, verify_cedar_switch_policy],
                callback_handler=None,
            )
            brief = str(agent(user_prompt)).strip()
            return {"brief": brief, "briefEngine": engine, "toolTrace": tool_trace}
    except Exception as exc:
        tool_trace.append({"tool": "strands_fallback", "reason": str(exc)[:140]})

    # Deterministic fallback (works with zero API keys)
    vis = hub.get("effectiveVisibilityMeters", "N/A")
    best_alt = min(eval_result["counterfactuals"][1:], key=lambda c: c["pMissPct"], default=None)
    alt_line = (
        f" Best switch: {best_alt['title']} ({best_alt['pMissPct']}% miss risk)."
        if best_alt else ""
    )
    cedar_note = f" AWS Cedar gate: {cedar_audit['decision']} ({cedar_audit['summary']})."
    fallback = (
        f"{reg['decision']}: {itin['hubIcao']} reports {vis} m effective visibility "
        f"({hub.get('label', 'fog')}), putting your {itin['scheduledBufferMin']} min buffer at "
        f"{sim['pMissPct']}% miss risk (expected Leg 1 delay ~{sim['meanLeg1DelayMin']} min). "
        f"{reg['reason']}{alt_line}{cedar_note}"
    )
    return {"brief": fallback, "briefEngine": "deterministic-fallback", "toolTrace": tool_trace}
