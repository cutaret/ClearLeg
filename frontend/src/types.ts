export interface AirportWeather {
  icao: string;
  obsTime?: number;
  reportTime?: string;
  stalenessMinutes?: number;
  tempC?: number | null;
  dewPointC?: number | null;
  dewSpreadC?: number | null;
  windKt?: number | null;
  rawMetar?: string;
  rawTaf?: string;
  tafHasFog?: boolean;
  visibilityMeters?: number | null;
  minRvrMeters?: number | null;
  effectiveVisibilityMeters?: number | null;
  censoredBelow50m?: boolean;
  regime: string;
  severity: number;
  label: string;
  meta?: { iata?: string; city?: string; cat3?: string };
}

export interface FogStatusResponse {
  fetchedAt?: number;
  source: string;
  airports: Record<string, AirportWeather>;
}

export interface ReplayResponse {
  available: boolean;
  label: string;
  totalRecords: number;
  airports: Record<string, AirportWeather>;
  vidpTimeline: Array<{
    reportTime: string;
    obsTime: number;
    effectiveVisibilityMeters: number | null;
    dewSpreadC: number | null;
    regime: string;
    severity: number;
    rawMetar: string;
  }>;
}

export interface HistogramBin {
  label: string;
  midpoint: number;
  count: number;
  pct: number;
  isMissZone: boolean;
}

export interface CedarAudit {
  engine: string;
  principal: string;
  action: string;
  resource: string;
  decision: 'ALLOW' | 'DENY';
  allowed: boolean;
  policyIds: string[];
  matchedRules: string[];
  errors: string[];
  contextEvaluated: Record<string, number | boolean>;
  summary: string;
}

export interface EvaluateResponse {
  dataMode: string;
  itinerary: {
    originIcao: string;
    hubIcao: string;
    leg1ArrTime: string;
    leg2DepTime: string;
    scheduledBufferMin: number;
    leg1Mode: string;
    leg2Mode: string;
    transferType: string;
  };
  hubWeather: AirportWeather;
  originWeather: AirportWeather;
  simulation: {
    trials: number;
    pMiss: number;
    pMissPct: number;
    pSurvivePct: number;
    boardingCutoffMin: number;
    meanLeg1DelayMin: number;
    meanTransferMin: number;
    slackPercentiles: {
      p05: number;
      p20: number;
      p50: number;
      p80: number;
      p95: number;
    };
    histogram: HistogramBin[];
  };
  regretDecision: {
    decision: 'HOLD' | 'WATCH' | 'SWITCH_NOW';
    expectedHoldCostInr: number;
    effectiveHoldCostInr: number;
    switchCostInr: number;
    missCostInr: number;
    netSavingsSwitchingNowInr: number;
    stalenessMinutes: number;
    telemetryStale: boolean;
    minutesToBackupCutoff: number;
    reason: string;
  };
  counterfactuals: Array<{
    id: string;
    title: string;
    pMissPct: number;
    pSurvivePct: number;
    meanLeg1DelayMin: number;
    note: string;
  }>;
  backupTrains: Array<{
    number: string;
    name: string;
    origin: string;
    dest: string;
    dep: string;
    arr: string;
    class: string;
  }>;
  cedarAudit: CedarAudit;
  aiBrief?: {
    brief: string;
    briefEngine: string;
    toolTrace: Array<Record<string, unknown>>;
  };
}

export interface WatchdogTrip {
  tripId: string;
  executionStatus: string;
  alertSentAt: number | null;
  pollIntervalSeconds: number;
  remainingChecks: number;
  lastDecision?: string;
  lastCedarDecision?: string;
  checks: Array<{
    step: number;
    checkedAt: number;
    decision: string;
    pMissPct: number;
    cedarDecision: 'ALLOW' | 'DENY';
    cedarSummary: string;
    alertDispatched: boolean;
  }>;
}
