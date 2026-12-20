import hashlib
import math
import random
from typing import Any, Dict, List, Tuple
from shared.rail_timetable import find_backup_trains
# Baseline transfer profiles: (median_min, log_sigma, fog_road_sensitivity, boarding_cutoff_min)
TRANSFER_PROFILES: Dict[str, Tuple[float, float, float, int]] = {
    "FLIGHT_TO_TRAIN_DEL_NDLS": (78.0, 0.28, 0.35, 8),
    "FLIGHT_TO_FLIGHT_SAME_HUB": (45.0, 0.25, 0.15, 20),
    "TRAIN_TO_TRAIN_SAME_STATION": (16.0, 0.30, 0.10, 5),
    "FLIGHT_TO_TRAIN_SAME_CITY": (65.0, 0.30, 0.30, 8),
    "HUB_TO_ROAD_PICKUP": (28.0, 0.32, 0.45, 5),
    "ROAD_TO_STATION_OR_AIRPORT": (40.0, 0.32, 0.50, 15),
}
DIRECT_TOLERANCE_MIN: Dict[str, int] = {
    "FLIGHT": 45,
    "TRAIN": 45,
    "CAR": 35,
    "TWO_WHEELER": 20,
}
def _hhmm_to_min(hhmm: str) -> int:
    h, m = hhmm.strip().split(":")
    return int(h) * 60 + int(m)
def _min_to_hhmm(total_min: int) -> str:
    m = total_min % 1440
    return f"{m // 60:02d}:{m % 60:02d}"
def _lognormal_from_z(median: float, sigma: float, z: float) -> float:
    return math.exp(math.log(max(1.0, median)) + sigma * z)
def _delay_params_for_severity(severity: float, mode: str) -> Tuple[float, float, float, float]:
    """
    Returns (median_delay_min, log_sigma, heavy_tail_prob, heavy_tail_add_min)
    calibrated to North Indian winter fog disruption across air, rail, car, and 2-wheeler travel.
    """
    sev = max(0.0, min(1.0, severity))
    m = mode.upper()
    if m == "FLIGHT":
        if sev >= 0.85:  # CAT-IIIB (<175m)
            return (115.0, 0.55, 0.22, 95.0)
        if sev >= 0.70:  # CAT-III (175-350m)
            return (72.0, 0.52, 0.14, 70.0)
        if sev >= 0.50:  # CAT-II (350-550m)
            return (42.0, 0.48, 0.08, 45.0)
        if sev >= 0.35:  # LVP active
            return (24.0, 0.45, 0.04, 30.0)
        if sev >= 0.18:  # Mist watch
            return (14.0, 0.42, 0.02, 20.0)
        return (8.0, 0.38, 0.01, 15.0)
    if m == "CAR":
        if sev >= 0.85:  # Near-zero highway visibility (<175m)
            return (68.0, 0.48, 0.20, 55.0)
        if sev >= 0.70:  # Dense highway fog
            return (45.0, 0.45, 0.12, 35.0)
        if sev >= 0.50:  # Moderate fog slowdown
            return (28.0, 0.42, 0.06, 20.0)
        if sev >= 0.30:  # Low visibility caution
            return (15.0, 0.38, 0.03, 12.0)
        return (6.0, 0.32, 0.01, 8.0)
    if m == "TWO_WHEELER":
        # High fog-safety & cold-visibility penalty on open 2-wheelers
        if sev >= 0.85:
            return (92.0, 0.46, 0.26, 60.0)
        if sev >= 0.70:
            return (58.0, 0.44, 0.18, 40.0)
        if sev >= 0.50:
            return (36.0, 0.42, 0.10, 25.0)
        if sev >= 0.30:
            return (19.0, 0.38, 0.04, 15.0)
        return (5.0, 0.30, 0.01, 8.0)
    # TRAIN
    if sev >= 0.80:
        return (85.0, 0.50, 0.18, 75.0)
    if sev >= 0.55:
        return (45.0, 0.46, 0.10, 45.0)
    if sev >= 0.30:
        return (20.0, 0.42, 0.04, 25.0)
    return (7.0, 0.35, 0.01, 15.0)
def run_correlated_monte_carlo(
    scheduled_buffer_min: int,
    leg1_mode: str,
    leg2_mode: str,
    transfer_type: str,
    hub_severity: float,
    origin_severity: float = 0.05,
    leg2_corridor_severity: float = 0.10,
    known_leg1_delay_min: int = 0,
    known_leg2_delay_min: int = 0,
    same_hub_correlation: float = 0.65,
    trials: int = 5000,
    seed_key: str = "clearleg-default",
    direct_trip: bool = False,
) -> Dict[str, Any]:
    """
    Correlated Monte Carlo survival/disruption solver.
    - Connecting trips: couples Leg 1 arrival delay, transfer time, and Leg 2 departure delay via Z_fog.
    - Direct (1-stop) trips: evaluates Leg 1 delay & fog safety against mode-specific disruption tolerance.
    """
    seed = int(hashlib.sha256(seed_key.encode("utf-8")).hexdigest()[:8], 16)
    rng = random.Random(seed)
    eff_leg1_sev = min(1.0, max(hub_severity, 0.75 * origin_severity + 0.35 * hub_severity))
    l1_med, l1_sig, l1_ht_p, l1_ht_add = _delay_params_for_severity(eff_leg1_sev, leg1_mode)
    l2_med, l2_sig, l2_ht_p, l2_ht_add = _delay_params_for_severity(leg2_corridor_severity, leg2_mode)
    if direct_trip:
        cutoff_min = 0
        tolerance_min = DIRECT_TOLERANCE_MIN.get(leg1_mode.upper(), 45)
        xfer_med_adj, xfer_sig, xfer_fog_sens = 0.0, 0.1, 0.0
    else:
        xfer_med, xfer_sig, xfer_fog_sens, cutoff_min = TRANSFER_PROFILES.get(
            transfer_type, TRANSFER_PROFILES["FLIGHT_TO_TRAIN_DEL_NDLS"]
        )
        xfer_med_adj = xfer_med * (1.0 + xfer_fog_sens * hub_severity)
        tolerance_min = scheduled_buffer_min
    rho1 = max(0.0, min(0.95, same_hub_correlation))
    rho1_rem = math.sqrt(1.0 - rho1 * rho1)
    rho2 = 0.45 if leg2_mode == "FLIGHT" else (0.22 if leg2_mode == "TRAIN" else 0.0)
    rho2_rem = math.sqrt(max(0.0, 1.0 - rho2 * rho2))
    rho_t = 0.40 * xfer_fog_sens
    rho_t_rem = math.sqrt(max(0.0, 1.0 - rho_t * rho_t))
    leg2_is_road = leg2_mode in ("CAR", "TWO_WHEELER")
    slacks: List[float] = []
    misses = 0
    leg1_delays_sum = 0.0
    xfer_sum = 0.0
    bin_edges = list(range(-150, 165, 15))
    bin_counts = [0] * (len(bin_edges) + 1)
    for _ in range(trials):
        z_fog = rng.gauss(0.0, 1.0)
        u1 = rho1 * z_fog + rho1_rem * rng.gauss(0.0, 1.0)
        u2 = rho2 * z_fog + rho2_rem * rng.gauss(0.0, 1.0)
        ut = rho_t * z_fog + rho_t_rem * rng.gauss(0.0, 1.0)
        d1 = max(float(known_leg1_delay_min), _lognormal_from_z(l1_med, l1_sig, u1))
        if rng.random() < l1_ht_p:
            d1 += l1_ht_add * (0.6 + 0.8 * rng.random())
        if direct_trip:
            xfer = 0.0
            slack = float(tolerance_min) - d1
        else:
            xfer = _lognormal_from_z(xfer_med_adj, xfer_sig, ut)
            if leg2_is_road:
                # Personal car/2-wheeler does not gain a scheduled departure delay buffer;
                # highway fog adds directly to transfer/onward travel friction.
                road_fog_add = _lognormal_from_z(l2_med, l2_sig, u2)
                slack = float(scheduled_buffer_min) - (d1 + xfer + 0.55 * road_fog_add)
            else:
                d2 = max(float(known_leg2_delay_min), _lognormal_from_z(l2_med, l2_sig, u2))
                if rng.random() < l2_ht_p:
                    d2 += l2_ht_add * (0.5 + 0.7 * rng.random())
                slack = (scheduled_buffer_min + d2) - (d1 + xfer)
        slacks.append(slack)
        leg1_delays_sum += d1
        xfer_sum += xfer
        if slack < cutoff_min:
            misses += 1
        placed = False
        for idx, edge in enumerate(bin_edges):
            if slack < edge:
                bin_counts[idx] += 1
                placed = True
                break
        if not placed:
            bin_counts[-1] += 1
    slacks.sort()
    def pct(p: float) -> float:
        i = min(trials - 1, max(0, int(round(p * (trials - 1)))))
        return round(slacks[i], 1)
    p_miss = round(misses / trials, 4)
    histogram = []
    for idx in range(len(bin_counts)):
        if idx == 0:
            label = f"<{bin_edges[0]}m"
            midpoint = bin_edges[0] - 10
        elif idx == len(bin_edges):
            label = f">{bin_edges[-1]}m"
            midpoint = bin_edges[-1] + 10
        else:
            label = f"{bin_edges[idx - 1]} to {bin_edges[idx]}m"
            midpoint = (bin_edges[idx - 1] + bin_edges[idx]) / 2
        histogram.append({
            "label": label,
            "midpoint": midpoint,
            "count": bin_counts[idx],
            "pct": round(100.0 * bin_counts[idx] / trials, 2),
            "isMissZone": midpoint < cutoff_min,
        })
    return {
        "trials": trials,
        "pMiss": p_miss,
        "pMissPct": round(p_miss * 100.0, 1),
        "pSurvivePct": round((1.0 - p_miss) * 100.0, 1),
        "boardingCutoffMin": cutoff_min,
        "meanLeg1DelayMin": round(leg1_delays_sum / trials, 1),
        "meanTransferMin": round(xfer_sum / trials, 1),
        "slackPercentiles": {
            "p05": pct(0.05),
            "p20": pct(0.20),
            "p50": pct(0.50),
            "p80": pct(0.80),
            "p95": pct(0.95),
        },
        "histogram": histogram,
    }
def evaluate_regret_stopping_rule(
    p_miss: float,
    staleness_minutes: int,
    minutes_to_backup_cutoff: int = 120,
    switch_cost_inr: int = 1200,
    miss_cost_inr: int = 6500,
) -> Dict[str, Any]:
    """
    Optimal Alert-Timing / Expected Regret rule:
    Compares Expected Cost(Hold & Wait) vs Cost(Switch Now), accounting for
    telemetry staleness and shrinking backup-seat availability.
    """
    expected_hold_cost = round(p_miss * miss_cost_inr)
    scarcity_multiplier = 1.0 + max(0.0, (120 - minutes_to_backup_cutoff) / 180.0)
    effective_hold_cost = round(expected_hold_cost * scarcity_multiplier)
    net_savings = effective_hold_cost - switch_cost_inr
    stale = staleness_minutes >= 45
    if net_savings >= 0 and (p_miss >= 0.48 or (minutes_to_backup_cutoff <= 90 and p_miss >= 0.35)):
        decision = "SWITCH_NOW"
        reason = (
            f"Expected disruption loss (₹{effective_hold_cost:,}) exceeds switching cost "
            f"(₹{switch_cost_inr:,}) with {minutes_to_backup_cutoff} min left before cutoff."
        )
    elif p_miss >= 0.22 or stale:
        decision = "WATCH"
        reason = (
            f"Elevated risk ({round(p_miss * 100, 1)}%)"
            + (
                f" and METAR is {staleness_minutes}m old—re-check next update."
                if stale
                else "—monitor next METAR before switching."
            )
        )
    else:
        decision = "HOLD"
        reason = f"Survival odds are strong ({round((1 - p_miss) * 100, 1)}%); switching now wastes ₹{switch_cost_inr:,}."
    return {
        "decision": decision,
        "expectedHoldCostInr": expected_hold_cost,
        "effectiveHoldCostInr": effective_hold_cost,
        "switchCostInr": switch_cost_inr,
        "missCostInr": miss_cost_inr,
        "netSavingsSwitchingNowInr": net_savings,
        "stalenessMinutes": staleness_minutes,
        "telemetryStale": stale,
        "minutesToBackupCutoff": minutes_to_backup_cutoff,
        "reason": reason,
    }
def evaluate_itinerary_with_counterfactuals(
    payload: Dict[str, Any],
    airports_weather: Dict[str, Dict[str, Any]],
) -> Dict[str, Any]:
    """Full evaluation: supports 1-stop direct trips and 2-stop multi-modal connections."""
    has_next_stop = bool(payload.get("hasNextStop", True))
    origin_icao = payload.get("originIcao", "VOGO").upper()
    hub_icao = payload.get("hubIcao", "VIDP").upper()
    leg1_arr = payload.get("leg1ArrTime", "06:40")
    leg2_dep = payload.get("leg2DepTime", "08:25")
    leg1_mode = payload.get("leg1Mode", "FLIGHT").upper()
    leg2_mode = payload.get("leg2Mode", "TRAIN").upper()
    dest_station = payload.get("destStation", "UMB").upper()
    hub_station = payload.get("hubStation", "NDLS").upper()
    if leg2_mode in ("CAR", "TWO_WHEELER"):
        default_xfer = "HUB_TO_ROAD_PICKUP"
    elif leg1_mode in ("CAR", "TWO_WHEELER"):
        default_xfer = "ROAD_TO_STATION_OR_AIRPORT"
    elif leg2_mode == "FLIGHT":
        default_xfer = "FLIGHT_TO_FLIGHT_SAME_HUB"
    elif hub_icao == "VIDP":
        default_xfer = "FLIGHT_TO_TRAIN_DEL_NDLS"
    else:
        default_xfer = "FLIGHT_TO_TRAIN_SAME_CITY"
    transfer_type = payload.get("transferType") or default_xfer
    known_l1_delay = int(payload.get("knownLeg1DelayMin", 0))
    known_l2_delay = int(payload.get("knownLeg2DelayMin", 0))
    mins_to_cutoff = int(payload.get("minutesToBackupCutoff", 110))
    switch_cost = int(payload.get("switchCostInr", 1200))
    miss_cost = int(payload.get("missCostInr", 6500))
    if has_next_stop:
        buf_min = _hhmm_to_min(leg2_dep) - _hhmm_to_min(leg1_arr)
        if buf_min < 0:
            buf_min += 1440
    else:
        buf_min = DIRECT_TOLERANCE_MIN.get(leg1_mode, 45)
    hub_wx = airports_weather.get(hub_icao, {"severity": 0.4, "stalenessMinutes": 20, "label": "Estimated"})
    orig_wx = airports_weather.get(origin_icao, {"severity": 0.05, "stalenessMinutes": 20, "label": "Normal"})
    hub_sev = float(hub_wx.get("severity", 0.4))
    orig_sev = float(orig_wx.get("severity", 0.05))
    leg2_sev = min(0.85, hub_sev * 0.75) if leg2_mode in ("TRAIN", "CAR", "TWO_WHEELER") else hub_sev
    staleness = int(hub_wx.get("stalenessMinutes", 20))
    seed_key = (
        f"{has_next_stop}-{origin_icao}-{hub_icao}-{leg1_mode}-{leg2_mode}-"
        f"{leg1_arr}-{leg2_dep}-{hub_sev:.2f}-{known_l1_delay}-{known_l2_delay}"
    )
    mc = run_correlated_monte_carlo(
        scheduled_buffer_min=buf_min,
        leg1_mode=leg1_mode,
        leg2_mode=leg2_mode,
        transfer_type=transfer_type,
        hub_severity=hub_sev,
        origin_severity=orig_sev,
        leg2_corridor_severity=leg2_sev,
        known_leg1_delay_min=known_l1_delay,
        known_leg2_delay_min=known_l2_delay,
        seed_key=seed_key,
        direct_trip=not has_next_stop,
    )
    regret = evaluate_regret_stopping_rule(
        p_miss=mc["pMiss"],
        staleness_minutes=staleness,
        minutes_to_backup_cutoff=mins_to_cutoff,
        switch_cost_inr=switch_cost,
        miss_cost_inr=miss_cost,
    )
    post_burnoff_sev = round(min(hub_sev, max(0.05, hub_sev * 0.28)), 2)
    cf_burnoff = run_correlated_monte_carlo(
        scheduled_buffer_min=buf_min,
        leg1_mode=leg1_mode,
        leg2_mode=leg2_mode,
        transfer_type=transfer_type,
        hub_severity=post_burnoff_sev,
        origin_severity=min(orig_sev, post_burnoff_sev),
        leg2_corridor_severity=post_burnoff_sev * 0.6,
        known_leg1_delay_min=0,
        known_leg2_delay_min=0,
        seed_key=f"{seed_key}-burnoff",
        direct_trip=not has_next_stop,
    )
    mode_label = {
        "FLIGHT": "Flight",
        "TRAIN": "Train",
        "CAR": "Car / Cab",
        "TWO_WHEELER": "2-Wheeler",
    }.get(leg1_mode, leg1_mode)
    current_title = (
        f"Current Plan ({leg1_arr} -> {leg2_dep}, {buf_min}m buffer)"
        if has_next_stop
        else f"Current Direct {mode_label} (~{leg1_arr} arrival)"
    )
    counterfactuals = [
        {
            "id": "current",
            "title": current_title,
            "pMissPct": mc["pMissPct"],
            "pSurvivePct": mc["pSurvivePct"],
            "meanLeg1DelayMin": mc["meanLeg1DelayMin"],
            "note": hub_wx.get("label", "Current hub conditions"),
        },
        {
            "id": "post_burnoff",
            "title": f"Post-Fog Window (~{_min_to_hhmm(_hhmm_to_min(leg1_arr) + 240)} arrival)",
            "pMissPct": cf_burnoff["pMissPct"],
            "pSurvivePct": cf_burnoff["pSurvivePct"],
            "meanLeg1DelayMin": cf_burnoff["meanLeg1DelayMin"],
            "note": "Radiative fog typically lifts 10:30-12:00 IST as solar heating opens dew-point spread.",
        },
    ]
    backups: List[Dict[str, Any]] = []
    if not has_next_stop:
        # Direct-trip mode alternatives (especially helpful for 2-wheelers & cars in dense fog)
        if leg1_mode == "TWO_WHEELER":
            cf_car = run_correlated_monte_carlo(
                scheduled_buffer_min=DIRECT_TOLERANCE_MIN["CAR"],
                leg1_mode="CAR",
                leg2_mode="CAR",
                transfer_type=transfer_type,
                hub_severity=hub_sev,
                origin_severity=orig_sev,
                seed_key=f"{seed_key}-switch-car",
                direct_trip=True,
            )
            counterfactuals.append({
                "id": "mode_car",
                "title": "Switch from 2-Wheeler to Car / Cab",
                "pMissPct": cf_car["pMissPct"],
                "pSurvivePct": cf_car["pSurvivePct"],
                "meanLeg1DelayMin": cf_car["meanLeg1DelayMin"],
                "note": "Fog lamps, defogger, and enclosed cabin substantially reduce highway fog risk.",
            })
        if leg1_mode in ("TWO_WHEELER", "CAR"):
            cf_rail = run_correlated_monte_carlo(
                scheduled_buffer_min=DIRECT_TOLERANCE_MIN["TRAIN"],
                leg1_mode="TRAIN",
                leg2_mode="TRAIN",
                transfer_type=transfer_type,
                hub_severity=hub_sev * 0.75,
                origin_severity=orig_sev * 0.75,
                seed_key=f"{seed_key}-switch-train",
                direct_trip=True,
            )
            counterfactuals.append({
                "id": "mode_train",
                "title": "Take Intercity Train / Shatabdi Instead",
                "pMissPct": cf_rail["pMissPct"],
                "pSurvivePct": cf_rail["pSurvivePct"],
                "meanLeg1DelayMin": cf_rail["meanLeg1DelayMin"],
                "note": "Avoids low-visibility highway driving and sudden pile-up hazards.",
            })
    else:
        backups = find_backup_trains(hub_station, dest_station, leg2_dep) if leg2_mode == "TRAIN" else []
        if backups:
            b = backups[0]
            b_buf = _hhmm_to_min(b["dep"]) - _hhmm_to_min(leg1_arr)
            if b_buf < 0:
                b_buf += 1440
            cf_train = run_correlated_monte_carlo(
                scheduled_buffer_min=b_buf,
                leg1_mode=leg1_mode,
                leg2_mode="TRAIN",
                transfer_type=transfer_type,
                hub_severity=hub_sev,
                origin_severity=orig_sev,
                leg2_corridor_severity=max(0.10, hub_sev * 0.35),
                known_leg1_delay_min=known_l1_delay,
                known_leg2_delay_min=0,
                seed_key=f"{seed_key}-train-{b['number']}",
            )
            counterfactuals.append({
                "id": f"train_{b['number']}",
                "title": f"Keep Leg 1 -> Switch to {b['number']} {b['name']} ({b['dep']} IST)",
                "pMissPct": cf_train["pMissPct"],
                "pSurvivePct": cf_train["pSurvivePct"],
                "meanLeg1DelayMin": cf_train["meanLeg1DelayMin"],
                "note": f"Expands buffer to {b_buf} min while keeping your morning departure.",
            })
    if leg1_mode == "FLIGHT":
        alt_icao = "VOHS" if hub_icao == "VIDP" else "VIJP"
        alt_wx = airports_weather.get(alt_icao)
        if alt_wx:
            alt_sev = float(alt_wx.get("severity", 0.1))
            cf_alt = run_correlated_monte_carlo(
                scheduled_buffer_min=max(90, buf_min),
                leg1_mode="FLIGHT",
                leg2_mode="FLIGHT",
                transfer_type="FLIGHT_TO_FLIGHT_SAME_HUB",
                hub_severity=alt_sev,
                origin_severity=orig_sev,
                leg2_corridor_severity=alt_sev,
                seed_key=f"{seed_key}-alt-{alt_icao}",
                direct_trip=not has_next_stop,
            )
            counterfactuals.append({
                "id": f"hub_{alt_icao}",
                "title": f"Reroute via {alt_icao} ({alt_wx.get('label', 'Live METAR')})",
                "pMissPct": cf_alt["pMissPct"],
                "pSurvivePct": cf_alt["pSurvivePct"],
                "meanLeg1DelayMin": cf_alt["meanLeg1DelayMin"],
                "note": f"Live visibility at {alt_icao}: {alt_wx.get('effectiveVisibilityMeters', 'N/A')} m.",
            })
    return {
        "itinerary": {
            "hasNextStop": has_next_stop,
            "originIcao": origin_icao,
            "hubIcao": hub_icao,
            "leg1ArrTime": leg1_arr,
            "leg2DepTime": leg2_dep if has_next_stop else leg1_arr,
            "scheduledBufferMin": buf_min,
            "leg1Mode": leg1_mode,
            "leg2Mode": leg2_mode if has_next_stop else "NONE",
            "hubStation": hub_station,
            "destStation": dest_station if has_next_stop else hub_station,
            "transferType": transfer_type,
        },
        "hubWeather": hub_wx,
        "originWeather": orig_wx,
        "simulation": mc,
        "regretDecision": regret,
        "counterfactuals": counterfactuals,
        "backupTrains": backups,
    }