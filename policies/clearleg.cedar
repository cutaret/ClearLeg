@id("permit-advisory-and-lookup")
permit(
  principal == Agent::"clearleg-advisor",
  action in [Action::"issue_watch_advisory", Action::"lookup_backup_trains"],
  resource
);

@id("permit-switch-alert-when-regret-crossed")
permit(
  principal == Agent::"clearleg-advisor",
  action == Action::"trigger_switch_alert",
  resource
)
when {
  context.net_savings_inr >= 0 &&
  (context.p_miss_pct >= 48 || (context.minutes_to_backup_cutoff <= 90 && context.p_miss_pct >= 35))
};

@id("forbid-stale-telemetry-switch")
forbid(
  principal,
  action == Action::"trigger_switch_alert",
  resource
)
when {
  context.staleness_minutes >= 45
};

@id("forbid-duplicate-alert")
forbid(
  principal,
  action == Action::"trigger_switch_alert",
  resource
)
when {
  context.alert_already_sent == true
};
