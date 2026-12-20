from pathlib import Path
from typing import Any, Dict, List
from cedarpy import Decision, is_authorized

POLICY_PATH = Path(__file__).resolve().parents[2] / "policies" / "clearleg.cedar"

# Maps Cedar's static policy indices to readable rule labels matching policies/clearleg.cedar
POLICY_LABELS = {
    "policy0": "permit-advisory-and-lookup",
    "policy1": "permit-switch-alert-when-regret-crossed",
    "policy2": "forbid-stale-telemetry-switch (METAR >= 45m old)",
    "policy3": "forbid-duplicate-alert (idempotency lock active)",
}


def load_policy_text() -> str:
    return POLICY_PATH.read_text(encoding="utf-8")


def authorize_action(
    action: str,
    trip_id: str,
    p_miss_pct: float,
    net_savings_inr: int,
    staleness_minutes: int,
    minutes_to_backup_cutoff: int,
    alert_already_sent: bool = False,
) -> Dict[str, Any]:
    """
    Deterministic AWS Cedar authorization gate evaluated against server-side
    physics & telemetry state (never trusting mutable LLM arguments).
    """
    policies = load_policy_text()
    context = {
        "p_miss_pct": int(round(p_miss_pct)),
        "net_savings_inr": int(round(net_savings_inr)),
        "staleness_minutes": int(staleness_minutes),
        "minutes_to_backup_cutoff": int(minutes_to_backup_cutoff),
        "alert_already_sent": bool(alert_already_sent),
    }
    request = {
        "principal": 'Agent::"clearleg-advisor"',
        "action": f'Action::"{action}"',
        "resource": f'Trip::"{trip_id}"',
        "context": context,
    }

    result = is_authorized(request, policies, [])
    reasons: List[str] = list(getattr(result.diagnostics, "reasons", []) or [])
    errors: List[str] = [str(e) for e in (getattr(result.diagnostics, "errors", []) or [])]

    matched_rules = [POLICY_LABELS.get(pid, pid) for pid in reasons]
    allowed = result.decision == Decision.Allow

    if allowed:
        summary = f"ALLOW via {', '.join(matched_rules) if matched_rules else 'Cedar permit policy'}"
    elif matched_rules:
        summary = f"DENY blocked by {', '.join(matched_rules)}"
    else:
        summary = "DENY by Cedar default-deny (regret or miss-risk threshold not met)"

    return {
        "engine": "aws-cedar-4.12",
        "principal": request["principal"],
        "action": action,
        "resource": request["resource"],
        "decision": "ALLOW" if allowed else "DENY",
        "allowed": allowed,
        "policyIds": reasons,
        "matchedRules": matched_rules,
        "errors": errors,
        "contextEvaluated": context,
        "summary": summary,
    }
