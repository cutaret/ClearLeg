import { useEffect, useMemo, useRef, useState } from 'react';
import Lenis from 'lenis';
import 'lenis/dist/lenis.css';
import type {
  AirportWeather,
  EvaluateResponse,
  FogStatusResponse,
  ReplayResponse,
  WatchdogTrip,
} from './types';
import {
  AIRPORTS,
  AIRPORT_MAP,
  RAIL_STATIONS,
  REGIONS,
  STATION_MAP,
  type RegionKey,
  type TransportMode,
} from './cities';
import FogMap3D from './FogMap3D';

const API_BASE = import.meta.env.VITE_API_BASE || 'http://127.0.0.1:8001';

const MODE_LABELS: Record<TransportMode, string> = {
  FLIGHT: 'Flight',
  TRAIN: 'Train (IRCTC)',
  CAR: 'Car / Cab',
  TWO_WHEELER: '2-Wheeler',
};

interface ForecastDaySummary {
  dayOffset: number;
  date: string;
  dayLabel: string;
  shortDate: string;
  confidence: string;
  horizonLabel: string;
  confidenceNote: string;
  fogHubCount: number;
}

interface Forecast7DayResponse {
  source: string;
  timezone: string;
  hour: number;
  days: ForecastDaySummary[];
  byDay: Record<string, Record<string, AirportWeather>>;
}

interface EvaluateWithForecast extends EvaluateResponse {
  forecastMeta?: ForecastDaySummary;
}

function fogBadge(wx?: AirportWeather): { label: string; dot: string } {
  if (!wx) return { label: 'Estimated', dot: 'dot-slate' };
  const r = wx.regime || '';
  if (r.includes('CAT_IIIB')) return { label: 'Severe Fog', dot: 'dot-red' };
  if (r.includes('CAT_III') || r.includes('CAT_II')) return { label: 'Dense Fog', dot: 'dot-red' };
  if (r.includes('LVP') || r.includes('MIST') || r === 'UNKNOWN') {
    return { label: 'Low Visibility', dot: 'dot-amber' };
  }
  return { label: 'Clear', dot: 'dot-green' };
}

function fmtVis(m?: number | null): string {
  if (m === null || m === undefined) return 'Est.';
  return m >= 1000 ? `${(m / 1000).toFixed(1).replace(/\.0$/, '')} km` : `${m} m`;
}

function fmt12h(hhmm: string): string {
  const [hStr, mStr] = hhmm.split(':');
  const h = Number(hStr);
  const m = Number(mStr);
  if (Number.isNaN(h) || Number.isNaN(m)) return hhmm;
  const suffix = h >= 12 ? 'PM' : 'AM';
  const h12 = h % 12 === 0 ? 12 : h % 12;
  return `${h12}:${String(m).padStart(2, '0')} ${suffix}`;
}

function addMin(hhmm: string, delta: number): string {
  const [hStr, mStr] = hhmm.split(':');
  const total = (Number(hStr) * 60 + Number(mStr) + Math.round(delta) + 1440) % 1440;
  return fmt12h(
    `${String(Math.floor(total / 60)).padStart(2, '0')}:${String(total % 60).padStart(2, '0')}`
  );
}

function cleanOptionTitle(title: string): string {
  return title
    .replace('Keep Leg 1 -> Switch to ', 'Switch to ')
    .replace('Keep Flight -> Switch to ', 'Switch to ')
    .replace('Reroute via VOHS', 'Connect via Hyderabad')
    .replace('Reroute via VIJP', 'Connect via Jaipur')
    .replace('(Normal Operations)', '(Clear weather)');
}

interface EvalOverrides {
  dayOffset?: number;
  hasNextStop?: boolean;
  originIcao?: string;
  hubIcao?: string;
  leg1ArrTime?: string;
  leg2DepTime?: string;
  leg1Mode?: TransportMode;
  leg2Mode?: TransportMode;
  destStation?: string;
  knownLeg1DelayMin?: number;
  knownLeg2DelayMin?: number;
  replayMode?: boolean;
  overrideVis?: number | null;
  simulateStale?: boolean;
  simulateDuplicate?: boolean;
}

export default function App() {
  const [tab, setTab] = useState<'advisor' | 'cities' | 'engine'>('advisor');
  const [showSliders, setShowSliders] = useState(false);

  const [replayMode, setReplayMode] = useState(false);
  const [dayOffset, setDayOffset] = useState(0); // 0 = Today .. 6 = +6 days
  const [liveFog, setLiveFog] = useState<FogStatusResponse | null>(null);
  const [forecast7d, setForecast7d] = useState<Forecast7DayResponse | null>(null);
  const [replayData, setReplayData] = useState<ReplayResponse | null>(null);
  const [cedarPolicyText, setCedarPolicyText] = useState('');
  const [showPolicy, setShowPolicy] = useState(false);

  // Cities directory filter state
  const [cityQuery, setCityQuery] = useState('');
  const [regionFilter, setRegionFilter] = useState<'All' | RegionKey>('All');

  // Itinerary state
  const [hasNextStop, setHasNextStop] = useState(true);
  const [nlText, setNlText] = useState(
    'Flying Goa to Delhi landing 06:40 AM, catching 08:25 AM Shatabdi to Ambala'
  );
  const [originIcao, setOriginIcao] = useState('VOGO');
  const [hubIcao, setHubIcao] = useState('VIDP');
  const [leg1Mode, setLeg1Mode] = useState<TransportMode>('FLIGHT');
  const [leg1ArrTime, setLeg1ArrTime] = useState('06:40');
  const [leg2Mode, setLeg2Mode] = useState<TransportMode>('TRAIN');
  const [leg2DepTime, setLeg2DepTime] = useState('08:25');
  const [destStation, setDestStation] = useState('UMB');
  const [knownLeg1DelayMin, setKnownLeg1DelayMin] = useState(0);
  const [knownLeg2DelayMin, setKnownLeg2DelayMin] = useState(0);
  const [overrideVis, setOverrideVis] = useState<number | null>(null);

  // Cedar red-team toggles (Engine tab)
  const [simulateStale, setSimulateStale] = useState(false);
  const [simulateDuplicate, setSimulateDuplicate] = useState(false);

  // Evaluation & Watchdog
  const [evalRes, setEvalRes] = useState<EvaluateWithForecast | null>(null);
  const [parserEngine, setParserEngine] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [watchdog, setWatchdog] = useState<WatchdogTrip | null>(null);

  const evalReqId = useRef(0);
  const watchdogPollRef = useRef<number | null>(null);
  const lenisRef = useRef<Lenis | null>(null);

  useEffect(() => {
    const lenis = new Lenis({
      autoRaf: true,
      duration: 1.0,
      easing: (t) => Math.min(1, 1.001 - Math.pow(2, -10 * t)),
      smoothWheel: true,
      wheelMultiplier: 0.95,
    });
    lenisRef.current = lenis;
    return () => {
      lenis.destroy();
      lenisRef.current = null;
    };
  }, []);

  useEffect(() => {
    lenisRef.current?.scrollTo(0, { duration: 0.55 });
  }, [tab]);

  // Reload 7-day hourly forecast slice whenever arrival hour changes (served from 30m backend cache)
  const arrivalHour = useMemo(() => {
    const h = Number(leg1ArrTime.split(':')[0]);
    return Number.isNaN(h) ? 6 : Math.max(0, Math.min(23, h));
  }, [leg1ArrTime]);

  useEffect(() => {
    fetch(`${API_BASE}/forecast-7day?hour=${arrivalHour}`)
      .then((r) => (r.ok ? r.json() : null))
      .then((fc: Forecast7DayResponse | null) => {
        if (fc) setForecast7d(fc);
      })
      .catch(() => {
        /* handled by main load error banner */
      });
  }, [arrivalHour]);

  const buildPayload = (ov: EvalOverrides = {}) => {
    const curDay = ov.dayOffset ?? dayOffset;
    const curHasNext = ov.hasNextStop ?? hasNextStop;
    const curOrigin = ov.originIcao ?? originIcao;
    const curHub = ov.hubIcao ?? hubIcao;
    const curArr = ov.leg1ArrTime ?? leg1ArrTime;
    const curDep = ov.leg2DepTime ?? leg2DepTime;
    const curL1Mode = ov.leg1Mode ?? leg1Mode;
    const curL2Mode = ov.leg2Mode ?? leg2Mode;
    const curDest = ov.destStation ?? destStation;
    const curL1 = ov.knownLeg1DelayMin ?? knownLeg1DelayMin;
    const curL2 = ov.knownLeg2DelayMin ?? knownLeg2DelayMin;
    const curReplay = ov.replayMode ?? replayMode;
    const curVis = ov.overrideVis !== undefined ? ov.overrideVis : overrideVis;
    const curStale = ov.simulateStale ?? simulateStale;
    const curDup = ov.simulateDuplicate ?? simulateDuplicate;

    const hubStation = AIRPORT_MAP[curHub]?.defaultStation || 'NDLS';
    const transferType =
      curL2Mode === 'CAR' || curL2Mode === 'TWO_WHEELER'
        ? 'HUB_TO_ROAD_PICKUP'
        : curL1Mode === 'CAR' || curL1Mode === 'TWO_WHEELER'
        ? 'ROAD_TO_STATION_OR_AIRPORT'
        : curL2Mode === 'FLIGHT'
        ? 'FLIGHT_TO_FLIGHT_SAME_HUB'
        : curHub === 'VIDP'
        ? 'FLIGHT_TO_TRAIN_DEL_NDLS'
        : 'FLIGHT_TO_TRAIN_SAME_CITY';

    return {
      dayOffset: curDay,
      hasNextStop: curHasNext,
      originIcao: curOrigin,
      hubIcao: curHub,
      leg1Mode: curL1Mode,
      leg2Mode: curL2Mode,
      hubStation,
      destStation: curDest,
      leg1ArrTime: curArr,
      leg2DepTime: curDep,
      transferType,
      knownLeg1DelayMin: curL1,
      knownLeg2DelayMin: curL2,
      minutesToBackupCutoff: 105,
      switchCostInr: 1200,
      missCostInr: 6500,
      replayMode: curReplay,
      overrideHubVisibilityM: curVis,
      simulateStaleMinutes: curStale ? 60 : null,
      simulateAlertAlreadySent: curDup,
      includeBrief: true,
    };
  };

  const runEvaluate = async (ov: EvalOverrides = {}) => {
    const reqId = ++evalReqId.current;
    const payload = buildPayload(ov);
    setLoading(true);
    setError(null);

    try {
      const resp = await fetch(`${API_BASE}/evaluate`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const data: EvaluateWithForecast = await resp.json();
      if (reqId !== evalReqId.current) return;

      setEvalRes(data);

      if (
        !payload.replayMode &&
        payload.dayOffset === 0 &&
        payload.overrideHubVisibilityM === null &&
        payload.simulateStaleMinutes === null &&
        data.hubWeather?.icao
      ) {
        setLiveFog((prev) =>
          prev
            ? { ...prev, airports: { ...prev.airports, [data.hubWeather.icao]: data.hubWeather } }
            : prev
        );
      }
    } catch {
      if (reqId === evalReqId.current) {
        setError(`Cannot reach ClearLeg backend at ${API_BASE}. Make sure uvicorn is running on port 8001.`);
      }
    } finally {
      if (reqId === evalReqId.current) setLoading(false);
    }
  };

  useEffect(() => {
    Promise.all([
      fetch(`${API_BASE}/fog-status`).then((r) => r.json()),
      fetch(`${API_BASE}/replay/2026-12-17`).then((r) => r.json()),
      fetch(`${API_BASE}/cedar/policy`).then((r) => r.json()),
    ])
      .then(([live, replay, pol]) => {
        setLiveFog(live);
        setReplayData(replay);
        setCedarPolicyText(pol.policyText || '');
      })
      .catch(() => {
        setError(`Cannot reach ClearLeg backend at ${API_BASE}. Make sure uvicorn is running on port 8001.`);
      });

    runEvaluate();

    return () => {
      if (watchdogPollRef.current !== null) window.clearInterval(watchdogPollRef.current);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleSelectDay = (nextDay: number) => {
    setDayOffset(nextDay);
    setReplayMode(false);
    setOverrideVis(null);
    setWatchdog(null);
    runEvaluate({ dayOffset: nextDay, replayMode: false, overrideVis: null });
  };

  const handleCheckPrompt = async () => {
    const text =
      nlText.trim() || 'Flying Goa to Delhi landing 06:40 AM, catching 08:25 AM Shatabdi to Ambala';
    setLoading(true);
    setError(null);
    setWatchdog(null);

    try {
      const resp = await fetch(`${API_BASE}/parse-itinerary`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text }),
      });
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const p = await resp.json();

      const lower = text.toLowerCase();
      const next: EvalOverrides = {};

      if (/\b(tomorrow|tmrw)\b/.test(lower)) {
        setDayOffset(1);
        setReplayMode(false);
        next.dayOffset = 1;
        next.replayMode = false;
      } else if (/\bin\s+(\d)\s+days?\b/.test(lower)) {
        const m = lower.match(/\bin\s+(\d)\s+days?\b/);
        const d = Math.min(6, Math.max(0, Number(m?.[1] || 0)));
        setDayOffset(d);
        setReplayMode(false);
        next.dayOffset = d;
        next.replayMode = false;
      }

      if (/\b(bike|scooter|2-wheeler|two wheeler|motorcycle|scooty)\b/.test(lower)) {
        setLeg1Mode('TWO_WHEELER');
        next.leg1Mode = 'TWO_WHEELER';
      } else if (/\b(car|drive|driving|cab|taxi|uber|ola)\b/.test(lower)) {
        setLeg1Mode('CAR');
        next.leg1Mode = 'CAR';
      }

      if (/\b(direct|only|no connection|one stop|just going)\b/.test(lower)) {
        setHasNextStop(false);
        next.hasNextStop = false;
      }

      if (p.originIcao) {
        setOriginIcao(p.originIcao);
        next.originIcao = p.originIcao;
      }
      if (p.hubIcao) {
        setHubIcao(p.hubIcao);
        next.hubIcao = p.hubIcao;
      }
      if (p.leg1ArrTime) {
        setLeg1ArrTime(p.leg1ArrTime);
        next.leg1ArrTime = p.leg1ArrTime;
      }
      if (p.leg2DepTime) {
        setLeg2DepTime(p.leg2DepTime);
        next.leg2DepTime = p.leg2DepTime;
      }
      if (p.leg2Mode === 'TRAIN' || p.leg2Mode === 'FLIGHT') {
        setLeg2Mode(p.leg2Mode);
        next.leg2Mode = p.leg2Mode;
      }
      if (p.destStation) {
        setDestStation(p.destStation);
        next.destStation = p.destStation;
      }
      setParserEngine(p.parserEngine || 'parsed');
      setTab('advisor');
      await runEvaluate(next);
    } catch (e) {
      setError(`Could not read trip: ${e instanceof Error ? e.message : String(e)}`);
      setLoading(false);
    }
  };

  const applyScenario = (
    text: string,
    ov: Required<
      Pick<
        EvalOverrides,
        'hasNextStop' | 'originIcao' | 'hubIcao' | 'leg1Mode' | 'leg1ArrTime' | 'leg2DepTime' | 'leg2Mode' | 'destStation'
      >
    >,
    useReplay?: boolean,
    nextDay?: number
  ) => {
    const nextReplay = useReplay !== undefined ? useReplay : replayMode;
    const resolvedDay = nextDay !== undefined ? nextDay : nextReplay ? 0 : dayOffset;
    setNlText(text);
    setDayOffset(resolvedDay);
    setHasNextStop(ov.hasNextStop);
    setOriginIcao(ov.originIcao);
    setHubIcao(ov.hubIcao);
    setLeg1Mode(ov.leg1Mode);
    setLeg1ArrTime(ov.leg1ArrTime);
    setLeg2DepTime(ov.leg2DepTime);
    setLeg2Mode(ov.leg2Mode);
    setDestStation(ov.destStation);
    setKnownLeg1DelayMin(0);
    setKnownLeg2DelayMin(0);
    setOverrideVis(null);
    setReplayMode(nextReplay);
    setWatchdog(null);
    setTab('advisor');
    runEvaluate({
      ...ov,
      dayOffset: resolvedDay,
      knownLeg1DelayMin: 0,
      knownLeg2DelayMin: 0,
      overrideVis: null,
      replayMode: nextReplay,
    });
  };

  const selectCityAsHub = (icao: string) => {
    const city = AIRPORT_MAP[icao];
    if (!city) return;
    const nextOrigin = icao === 'VOGO' ? 'VABB' : originIcao === icao ? 'VABB' : originIcao;
    const nextDest = city.defaultStation in STATION_MAP ? city.defaultStation : 'UMB';
    applyScenario(
      hasNextStop
        ? `${MODE_LABELS[leg1Mode]} from ${AIRPORT_MAP[nextOrigin]?.city || 'Mumbai'} to ${city.city} arriving ${fmt12h(
            leg1ArrTime
          )}, onward ${MODE_LABELS[leg2Mode]} at ${fmt12h(leg2DepTime)}`
        : `Direct ${MODE_LABELS[leg1Mode]} from ${AIRPORT_MAP[nextOrigin]?.city || 'Mumbai'} to ${
            city.city
          } arriving ${fmt12h(leg1ArrTime)}`,
      {
        hasNextStop,
        originIcao: nextOrigin,
        hubIcao: icao,
        leg1Mode,
        leg1ArrTime,
        leg2DepTime,
        leg2Mode,
        destStation: nextDest,
      }
    );
  };

  const setConnectionMode = (nextHasStop: boolean) => {
    setHasNextStop(nextHasStop);
    setWatchdog(null);
    runEvaluate({ hasNextStop: nextHasStop });
  };

  const handleStartWatchdog = async () => {
    setError(null);
    if (watchdogPollRef.current !== null) {
      window.clearInterval(watchdogPollRef.current);
      watchdogPollRef.current = null;
    }
    try {
      const resp = await fetch(`${API_BASE}/watchdog/start`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ...buildPayload(), pollIntervalSeconds: 3, remainingChecks: 3 }),
      });
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const started = await resp.json();
      const tripId: string = started.tripId;
      setWatchdog({
        tripId,
        executionStatus: 'RUNNING',
        alertSentAt: null,
        pollIntervalSeconds: 3,
        remainingChecks: 3,
        checks: [],
      });

      watchdogPollRef.current = window.setInterval(async () => {
        try {
          const stResp = await fetch(`${API_BASE}/watchdog/${tripId}`);
          if (!stResp.ok) {
            if (watchdogPollRef.current !== null) window.clearInterval(watchdogPollRef.current);
            return;
          }
          const st: WatchdogTrip = await stResp.json();
          setWatchdog(st);
          if (st.executionStatus !== 'RUNNING' && watchdogPollRef.current !== null) {
            window.clearInterval(watchdogPollRef.current);
            watchdogPollRef.current = null;
          }
        } catch {
          if (watchdogPollRef.current !== null) window.clearInterval(watchdogPollRef.current);
        }
      }, 1400);
    } catch (e) {
      setError(`Could not start trip watch: ${e instanceof Error ? e.message : String(e)}`);
    }
  };

  const toggleReplay = () => {
    const next = !replayMode;
    setReplayMode(next);
    if (next) setDayOffset(0);
    setOverrideVis(null);
    setWatchdog(null);
    runEvaluate({ replayMode: next, dayOffset: next ? 0 : dayOffset, overrideVis: null });
  };

  const jumpTo = (id: string) => {
    const el = document.getElementById(id);
    if (el && lenisRef.current) {
      lenisRef.current.scrollTo(el, { offset: -84, duration: 0.65 });
    }
  };

  // Active 29-city weather snapshot: Replay -> Day 0 (Live NOAA + Open-Meteo fill) -> Days 1..6 (Open-Meteo hourly)
  const activeAirports: Record<string, AirportWeather> = useMemo(() => {
    if (replayMode) return replayData?.airports || {};
    const fcDay = forecast7d?.byDay?.[String(dayOffset)] || {};
    if (dayOffset === 0) {
      return { ...fcDay, ...(liveFog?.airports || {}) };
    }
    return fcDay;
  }, [replayMode, replayData, forecast7d, dayOffset, liveFog]);

  const activeDaySummary = forecast7d?.days?.[dayOffset] || evalRes?.forecastMeta;

  const filteredCities = useMemo(() => {
    const q = cityQuery.trim().toLowerCase();
    return AIRPORTS.filter((a) => {
      if (regionFilter !== 'All' && a.region !== regionFilter) return false;
      if (!q) return true;
      return (
        a.city.toLowerCase().includes(q) ||
        a.iata.toLowerCase().includes(q) ||
        a.icao.toLowerCase().includes(q) ||
        a.state.toLowerCase().includes(q)
      );
    });
  }, [cityQuery, regionFilter]);

  const maxHistPct = Math.max(1, ...(evalRes?.simulation.histogram.map((b) => b.pct) || [1]));

  const decision = evalRes?.regretDecision.decision;
  const isDirectRoad = !hasNextStop && (leg1Mode === 'CAR' || leg1Mode === 'TWO_WHEELER');

  const verdictMeta = !hasNextStop
    ? decision === 'SWITCH_NOW'
      ? {
          badge: leg1Mode === 'TWO_WHEELER' ? 'Unsafe for 2-wheeler' : 'High fog disruption',
          headline:
            leg1Mode === 'TWO_WHEELER'
              ? 'Avoid riding in this fog — wait for it to lift or take a car/train.'
              : leg1Mode === 'CAR'
              ? 'Dense fog expected — delay your drive until visibility improves.'
              : 'High risk of a major fog delay — consider a post-fog departure.',
          color: 'var(--danger)',
        }
      : decision === 'WATCH'
      ? {
          badge: 'Caution advised',
          headline: isDirectRoad
            ? 'Low visibility expected — allow extra time and use fog lights.'
            : 'Moderate fog delay risk — check again before leaving.',
          color: 'var(--watch)',
        }
      : {
          badge: 'Clear to go',
          headline: isDirectRoad
            ? 'Visibility looks clear for your drive or ride.'
            : 'Looking smooth — low fog disruption risk.',
          color: 'var(--safe)',
        }
    : decision === 'SWITCH_NOW'
    ? { badge: 'Rebook now', headline: 'Switch your onward leg before backups fill up.', color: 'var(--danger)' }
    : decision === 'WATCH'
    ? { badge: 'Monitor closely', headline: 'Hold for now — check again closer to departure.', color: 'var(--watch)' }
    : { badge: 'Looking safe', headline: 'Stick with your current connection.', color: 'var(--safe)' };

  const backups = evalRes ? evalRes.counterfactuals.slice(1) : [];
  const safestId = backups.reduce<string | null>((best, cur) => {
    if (!best) return cur.id;
    const prev = backups.find((x) => x.id === best);
    return prev && cur.pMissPct < prev.pMissPct ? cur.id : best;
  }, null);

  const hubCity = AIRPORT_MAP[evalRes?.itinerary.hubIcao || hubIcao]?.city || hubIcao;
  const leg1Noun = MODE_LABELS[leg1Mode].toLowerCase();
  const leg2Noun = MODE_LABELS[leg2Mode].toLowerCase();

  return (
    <div>
      {/* Full-Width Single-Row Navigation */}
      <header className="header">
        <div className="header-inner">
          <button className="brand-btn" onClick={() => setTab('advisor')}>
            <span className="brand-dot" aria-hidden="true">
              <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4">
                <path d="M22 2L11 13" />
                <path d="M22 2L15 22L11 13L2 9L22 2Z" />
              </svg>
            </span>
            ClearLeg
          </button>

          <nav className="nav-tabs" aria-label="Main navigation">
            <button
              className={`nav-tab ${tab === 'advisor' ? 'active' : ''}`}
              onClick={() => setTab('advisor')}
            >
              Trip Advisor
            </button>
            <button
              className={`nav-tab ${tab === 'cities' ? 'active' : ''}`}
              onClick={() => setTab('cities')}
            >
              All Cities ({AIRPORTS.length})
            </button>
            <button
              className={`nav-tab ${tab === 'engine' ? 'active' : ''}`}
              onClick={() => setTab('engine')}
            >
              Engine (AWS)
            </button>
          </nav>

          <div className="nav-actions">
            <button
              className={`pill-btn ${replayMode ? 'replay' : ''}`}
              onClick={toggleReplay}
              title="Toggle live 7-day forecast vs Dec 17–18 archived fog wave"
            >
              <span className={`dot ${replayMode ? 'dot-amber' : 'dot-green'}`} />
              {replayMode ? 'Dec 17 Fog Replay' : '7-Day Live Forecast'}
            </button>
          </div>
        </div>
      </header>

      <main className="workspace">
        {error && <div className="notice-bar notice-error">{error}</div>}

        {replayMode && (
          <div className="notice-bar notice-replay">
            <span>
              Viewing archived <strong>Dec 17–18, 2026</strong> North India winter fog ({replayData?.totalRecords ?? 400}{' '}
              NOAA reports).
            </span>
            <button className="link-btn" onClick={toggleReplay}>
              Switch to live 7-day forecast
            </button>
          </div>
        )}

        {/* ==================== TAB 1: FULL-WIDTH SPLIT TRIP ADVISOR ==================== */}
        {tab === 'advisor' && (
          <div className="split-grid fade-in">
            <div className="left-pane">
              <section className="planner-card">
                <h1 className="planner-title">Check your winter trip (up to 7 days ahead)</h1>

                <div className="prompt-box">
                  <input
                    type="text"
                    value={nlText}
                    onChange={(e) => setNlText(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter') handleCheckPrompt();
                    }}
                    placeholder="e.g. Driving Delhi to Chandigarh tomorrow 7 AM, or Mumbai to Lucknow train..."
                  />
                  <button className="primary-btn" onClick={handleCheckPrompt} disabled={loading}>
                    {loading ? 'Checking...' : 'Check'}
                  </button>
                </div>

                {/* One-Click Scenarios */}
                <div className="quick-chips">
                  <button
                    className="q-chip"
                    onClick={() =>
                      applyScenario(
                        'Mumbai to Lucknow landing 6:40 AM, catching 8:25 AM train during Dec 17 fog',
                        {
                          hasNextStop: true,
                          originIcao: 'VABB',
                          hubIcao: 'VILK',
                          leg1Mode: 'FLIGHT',
                          leg1ArrTime: '06:40',
                          leg2DepTime: '08:25',
                          leg2Mode: 'TRAIN',
                          destStation: 'LKO',
                        },
                        true,
                        0
                      )
                    }
                  >
                    <span className="dot dot-red" /> Lucknow Flight → Train (100m)
                  </button>
                  <button
                    className="q-chip"
                    onClick={() =>
                      applyScenario(
                        'Direct 2-wheeler ride Agra to Lucknow arriving 7:00 AM during Dec 17 fog',
                        {
                          hasNextStop: false,
                          originIcao: 'VIAG',
                          hubIcao: 'VILK',
                          leg1Mode: 'TWO_WHEELER',
                          leg1ArrTime: '07:00',
                          leg2DepTime: '08:25',
                          leg2Mode: 'CAR',
                          destStation: 'LKO',
                        },
                        true,
                        0
                      )
                    }
                  >
                    <span className="dot dot-red" /> Agra → Lucknow 2-Wheeler
                  </button>
                  <button
                    className="q-chip"
                    onClick={() =>
                      applyScenario(
                        'Direct car drive Delhi to Chandigarh tomorrow 7:00 AM',
                        {
                          hasNextStop: false,
                          originIcao: 'VIDP',
                          hubIcao: 'VICG',
                          leg1Mode: 'CAR',
                          leg1ArrTime: '07:00',
                          leg2DepTime: '09:00',
                          leg2Mode: 'CAR',
                          destStation: 'CDG',
                        },
                        false,
                        1
                      )
                    }
                  >
                    <span className="dot dot-green" /> Tomorrow: Delhi → Chandigarh Car
                  </button>
                </div>

                {/* 7-DAY TRAVEL DATE PICKER (Dots show fog outlook at your selected destination for each day) */}
                {forecast7d && forecast7d.days.length > 0 && (
                  <div className="date-strip-wrap">
                    <div className="date-strip-head">
                      <span>
                        <strong>Travel Date</strong> · {hubCity} at {fmt12h(leg1ArrTime)}
                      </span>
                      <span>
                        {replayMode
                          ? 'Archived replay'
                          : activeDaySummary
                          ? `${activeDaySummary.confidence} confidence`
                          : ''}
                      </span>
                    </div>
                    <div className="date-strip">
                      {forecast7d.days.map((d) => {
                        const dayHubWx =
                          d.dayOffset === 0
                            ? liveFog?.airports?.[hubIcao] || forecast7d.byDay?.['0']?.[hubIcao]
                            : forecast7d.byDay?.[String(d.dayOffset)]?.[hubIcao];
                        const dot = fogBadge(dayHubWx).dot;
                        const isSelected = !replayMode && dayOffset === d.dayOffset;
                        return (
                          <button
                            key={d.dayOffset}
                            type="button"
                            className={`day-pill ${isSelected ? 'active' : ''}`}
                            onClick={() => handleSelectDay(d.dayOffset)}
                            title={`${d.dayLabel} (${d.shortDate}): ${fmtVis(
                              dayHubWx?.effectiveVisibilityMeters
                            )} at ${hubCity}`}
                          >
                            <div className="day-pill-top">
                              <span className={`dot ${dot}`} />
                              <span>{d.dayLabel === 'Tomorrow' ? 'Tmrw' : d.dayLabel}</span>
                            </div>
                            <div className="day-pill-date tabular">{d.shortDate}</div>
                          </button>
                        );
                      })}
                    </div>
                  </div>
                )}

                {/* 1-Stop Direct vs. 2-Stop Connection Switcher */}
                <div className="trip-mode-bar">
                  <div className="mode-pills" role="tablist" aria-label="Trip stops">
                    <button
                      type="button"
                      className={`mode-pill ${!hasNextStop ? 'active' : ''}`}
                      onClick={() => setConnectionMode(false)}
                    >
                      Direct trip (1 stop)
                    </button>
                    <button
                      type="button"
                      className={`mode-pill ${hasNextStop ? 'active' : ''}`}
                      onClick={() => setConnectionMode(true)}
                    >
                      With connection (2 stops)
                    </button>
                  </div>
                </div>

                {/* LEG 1 */}
                <div className="form-grid-2">
                  <div className="field">
                    <label>Travel Mode</label>
                    <select
                      value={leg1Mode}
                      onChange={(e) => setLeg1Mode(e.target.value as TransportMode)}
                    >
                      <option value="FLIGHT">Flight</option>
                      <option value="TRAIN">Train (IRCTC)</option>
                      <option value="CAR">Car / Cab</option>
                      <option value="TWO_WHEELER">2-Wheeler</option>
                    </select>
                  </div>

                  <div className="field">
                    <label>{leg1Mode === 'FLIGHT' ? 'Scheduled Landing' : 'Target Arrival'}</label>
                    <input type="time" value={leg1ArrTime} onChange={(e) => setLeg1ArrTime(e.target.value)} />
                  </div>

                  <div className="field">
                    <label>From</label>
                    <select value={originIcao} onChange={(e) => setOriginIcao(e.target.value)}>
                      {AIRPORTS.map((a) => (
                        <option key={a.icao} value={a.icao}>
                          {a.city} ({a.iata})
                        </option>
                      ))}
                    </select>
                  </div>

                  <div className="field">
                    <label>{hasNextStop ? 'Connecting In' : 'Destination'}</label>
                    <select
                      value={hubIcao}
                      onChange={(e) => {
                        setHubIcao(e.target.value);
                        setOverrideVis(null);
                      }}
                    >
                      {AIRPORTS.map((a) => (
                        <option key={a.icao} value={a.icao}>
                          {a.city} ({a.iata})
                        </option>
                      ))}
                    </select>
                  </div>
                </div>

                {/* OPTIONAL LEG 2 */}
                {!hasNextStop ? (
                  <button
                    type="button"
                    className="add-stop-btn"
                    onClick={() => setConnectionMode(true)}
                  >
                    + Add onward connection (train, flight, car, or 2-wheeler)
                  </button>
                ) : (
                  <div className="leg-block fade-in">
                    <div className="leg-head">
                      <span>Onward Connection (Leg 2)</span>
                      <button
                        type="button"
                        className="remove-stop-btn"
                        onClick={() => setConnectionMode(false)}
                      >
                        × Remove next stop
                      </button>
                    </div>

                    <div className="form-grid-3" style={{ paddingTop: 0, borderTop: 'none' }}>
                      <div className="field">
                        <label>Onward Mode</label>
                        <select
                          value={leg2Mode}
                          onChange={(e) => setLeg2Mode(e.target.value as TransportMode)}
                        >
                          <option value="TRAIN">Train (IRCTC)</option>
                          <option value="FLIGHT">Connecting Flight</option>
                          <option value="CAR">Car / Cab</option>
                          <option value="TWO_WHEELER">2-Wheeler</option>
                        </select>
                      </div>

                      <div className="field">
                        <label>Final Stop</label>
                        <select value={destStation} onChange={(e) => setDestStation(e.target.value)}>
                          {RAIL_STATIONS.map((s) => (
                            <option key={s.code} value={s.code}>
                              {s.city} ({s.code})
                            </option>
                          ))}
                        </select>
                      </div>

                      <div className="field">
                        <label>
                          {leg2Mode === 'CAR' || leg2Mode === 'TWO_WHEELER' ? 'Start / Cutoff' : 'Onward Departs'}
                        </label>
                        <input
                          type="time"
                          value={leg2DepTime}
                          onChange={(e) => setLeg2DepTime(e.target.value)}
                        />
                      </div>
                    </div>
                  </div>
                )}

                <div className="planner-foot">
                  <button className="text-toggle" onClick={() => setShowSliders((v) => !v)}>
                    {showSliders ? '▾ Hide delay & fog test sliders' : '▸ Already delayed or test heavier fog?'}
                  </button>
                  <button className="primary-btn" onClick={() => runEvaluate()} disabled={loading}>
                    {loading ? 'Updating...' : 'Update forecast'}
                  </button>
                </div>

                {showSliders && (
                  <div className="sliders-grid fade-in">
                    <div>
                      <div className="slider-head">
                        <span>Leg 1 delayed</span>
                        <strong className="tabular">{knownLeg1DelayMin}m</strong>
                      </div>
                      <input
                        type="range"
                        min={0}
                        max={180}
                        step={15}
                        value={knownLeg1DelayMin}
                        onChange={(e) => setKnownLeg1DelayMin(Number(e.target.value))}
                      />
                    </div>
                    {hasNextStop && (
                      <div>
                        <div className="slider-head">
                          <span>Onward delayed</span>
                          <strong className="tabular">{knownLeg2DelayMin}m</strong>
                        </div>
                        <input
                          type="range"
                          min={0}
                          max={180}
                          step={15}
                          value={knownLeg2DelayMin}
                          onChange={(e) => setKnownLeg2DelayMin(Number(e.target.value))}
                        />
                      </div>
                    )}
                    <div>
                      <div className="slider-head">
                        <span>{hubCity} visibility</span>
                        <strong className="tabular">{overrideVis === null ? 'Actual' : `${overrideVis}m`}</strong>
                      </div>
                      <input
                        type="range"
                        min={40}
                        max={2000}
                        step={40}
                        value={overrideVis ?? (evalRes?.hubWeather.effectiveVisibilityMeters || 800)}
                        onChange={(e) => setOverrideVis(Number(e.target.value))}
                      />
                    </div>
                  </div>
                )}
              </section>

              {/* Quick Section Jump Bar */}
              {evalRes && (
                <>
                  <div className="jump-row">
                    <button className="jump-pill" onClick={() => jumpTo('sec-verdict')}>
                      Verdict
                    </button>
                    <button className="jump-pill" onClick={() => jumpTo('sec-backups')}>
                      Alternatives ({backups.length})
                    </button>
                    <button className="jump-pill" onClick={() => jumpTo('sec-watch')}>
                      Live Watch
                    </button>
                    <button className="jump-pill" onClick={() => setTab('cities')}>
                      Browse 29 Cities →
                    </button>
                  </div>

                  {/* Hero Verdict */}
                  <section id="sec-verdict" className="verdict-section">
                    <div className="verdict-status-row">
                      <span className={`status-badge status-${evalRes.regretDecision.decision}`}>
                        {verdictMeta.badge}
                      </span>
                      {!replayMode && activeDaySummary && (
                        <span className="horizon-pill">
                          {activeDaySummary.dayLabel} ({activeDaySummary.shortDate}) · {activeDaySummary.confidence}
                        </span>
                      )}
                      <span className="hub-weather-inline tabular">
                        {hubCity}: {fogBadge(evalRes.hubWeather).label} (
                        {fmtVis(evalRes.hubWeather.effectiveVisibilityMeters)})
                      </span>
                    </div>

                    <div className="verdict-hero-row">
                      <h2 className="verdict-h1">{verdictMeta.headline}</h2>
                      <div className="verdict-figure">
                        <div className="verdict-pct tabular" style={{ color: verdictMeta.color }}>
                          {evalRes.simulation.pMissPct}%
                        </div>
                        <div className="verdict-pct-label">
                          {hasNextStop
                            ? 'chance of missing'
                            : isDirectRoad
                            ? 'fog hazard / delay risk'
                            : 'chance of major delay'}
                        </div>
                      </div>
                    </div>

                    <p className="verdict-summary">
                      {!hasNextStop
                        ? `Your direct ${leg1Noun} to ${hubCity} currently faces an estimated ~${Math.round(
                            evalRes.simulation.meanLeg1DelayMin
                          )} minutes of fog slowdown or delay.`
                        : evalRes.regretDecision.netSavingsSwitchingNowInr > 0 &&
                          evalRes.regretDecision.decision === 'SWITCH_NOW'
                        ? `Switching early saves an estimated ₹${evalRes.regretDecision.netSavingsSwitchingNowInr.toLocaleString()} compared to getting stranded in ${hubCity}.`
                        : `Your ${evalRes.itinerary.scheduledBufferMin}-minute gap currently faces ~${Math.round(
                            evalRes.simulation.meanLeg1DelayMin
                          )} minutes of typical delay in ${hubCity}.`}
                      {!replayMode && dayOffset >= 5
                        ? ' Because this trip is 5–6 days out, enable Trip Watch below to get notified if fog intensifies.'
                        : ''}
                    </p>

                    {!hasNextStop ? (
                      <div className="journey-rail">
                        <div>
                          <div className="rail-step-kicker">Planned arrival</div>
                          <div className="rail-step-time tabular">{fmt12h(evalRes.itinerary.leg1ArrTime)}</div>
                          <div className="rail-step-sub">
                            {MODE_LABELS[leg1Mode]} into {hubCity}
                          </div>
                        </div>
                        <div>
                          <div className="rail-step-kicker">Expected arrival</div>
                          <div className="rail-step-time tabular">
                            {addMin(evalRes.itinerary.leg1ArrTime, evalRes.simulation.meanLeg1DelayMin)}
                          </div>
                          <div className="rail-step-sub tabular">
                            +{Math.round(evalRes.simulation.meanLeg1DelayMin)}m estimated fog delay
                          </div>
                        </div>
                        <div>
                          <div className="rail-step-kicker">Visibility outlook</div>
                          <div className="rail-step-time tabular">
                            {fmtVis(evalRes.hubWeather.effectiveVisibilityMeters)}
                          </div>
                          <div className="rail-step-sub">
                            {fogBadge(evalRes.hubWeather).label} at {hubCity}
                          </div>
                        </div>
                      </div>
                    ) : (
                      <div className="journey-rail">
                        <div>
                          <div className="rail-step-kicker">Expected arrival</div>
                          <div className="rail-step-time tabular">
                            {addMin(evalRes.itinerary.leg1ArrTime, evalRes.simulation.meanLeg1DelayMin)}
                          </div>
                          <div className="rail-step-sub tabular">
                            Sched. {fmt12h(evalRes.itinerary.leg1ArrTime)} (+
                            {Math.round(evalRes.simulation.meanLeg1DelayMin)}m)
                          </div>
                        </div>
                        <div>
                          <div className="rail-step-kicker">Ready for onward leg</div>
                          <div className="rail-step-time tabular">
                            {addMin(
                              evalRes.itinerary.leg1ArrTime,
                              evalRes.simulation.meanLeg1DelayMin + evalRes.simulation.meanTransferMin
                            )}
                          </div>
                          <div className="rail-step-sub tabular">
                            ~{Math.round(evalRes.simulation.meanTransferMin)}m transfer
                          </div>
                        </div>
                        <div>
                          <div className="rail-step-kicker">Onward {leg2Noun}</div>
                          <div className="rail-step-time tabular">{fmt12h(evalRes.itinerary.leg2DepTime)}</div>
                          <div className="rail-step-sub">
                            {evalRes.simulation.slackPercentiles.p50 < evalRes.simulation.boardingCutoffMin
                              ? `Short by ~${Math.abs(Math.round(evalRes.simulation.slackPercentiles.p50))}m`
                              : `~${Math.round(evalRes.simulation.slackPercentiles.p50)}m cushion`}
                          </div>
                        </div>
                      </div>
                    )}

                    {evalRes.aiBrief && (
                      <div className="guidance-note">
                        <p>{evalRes.aiBrief.brief}</p>
                        <div className="guidance-meta">
                          <span>
                            {!replayMode && activeDaySummary
                              ? activeDaySummary.confidenceNote
                              : 'Verified by AWS Cedar & Strands'}
                          </span>
                          <button className="link-btn" onClick={() => setTab('engine')}>
                            Inspect AWS proof →
                          </button>
                        </div>
                      </div>
                    )}
                  </section>

                  {/* Safer Alternatives */}
                  {backups.length > 0 && (
                    <section id="sec-backups" className="section-block">
                      <h2 className="section-heading">Safer alternatives</h2>
                      <p className="section-desc">Compared under the same {hubCity} visibility conditions.</p>

                      {backups.map((opt) => (
                        <div key={opt.id} className="plan-row">
                          <div>
                            <div className="plan-title">
                              <span>{cleanOptionTitle(opt.title)}</span>
                              {opt.id === safestId && <span className="best-pill">Safest</span>}
                            </div>
                            <div className="plan-note">{opt.note}</div>
                          </div>
                          <div className="plan-right tabular">
                            <div className="plan-chance">{opt.pSurvivePct}% smooth</div>
                            <div className="plan-delay">~{Math.round(opt.meanLeg1DelayMin)}m delay</div>
                          </div>
                        </div>
                      ))}
                    </section>
                  )}

                  {/* Zero-Spam Trip Watch */}
                  <section id="sec-watch" className="section-block" style={{ borderBottom: 'none' }}>
                    <div className="watch-header">
                      <div>
                        <h2 className="section-heading">Alert me once if fog worsens</h2>
                        <p className="section-desc" style={{ marginBottom: 0 }}>
                          Tracks your trip date automatically and sends at most one alert — blocks duplicates and stale
                          data.
                        </p>
                      </div>
                      <button
                        className="secondary-btn"
                        onClick={handleStartWatchdog}
                        disabled={watchdog?.executionStatus === 'RUNNING'}
                      >
                        {watchdog?.executionStatus === 'RUNNING' ? 'Watching...' : 'Test live watch'}
                      </button>
                    </div>

                    {watchdog && (
                      <div className="watch-feed fade-in">
                        {watchdog.checks.map((c) => (
                          <div key={c.step} className="watch-item">
                            <span>
                              <strong>Check {c.step}</strong> ·{' '}
                              <span className="tabular" style={{ color: 'var(--ink-2)' }}>
                                {c.pMissPct}% risk
                              </span>
                            </span>
                            <span
                              style={{
                                fontWeight: 600,
                                color: c.alertDispatched ? 'var(--safe)' : 'var(--ink-2)',
                              }}
                            >
                              {c.alertDispatched
                                ? 'Alert sent'
                                : c.cedarSummary.includes('duplicate')
                                ? 'Skipped (already notified)'
                                : 'No alert needed'}
                            </span>
                          </div>
                        ))}
                      </div>
                    )}
                  </section>
                </>
              )}
            </div>

            {/* RIGHT COLUMN: Sticky Full-Height Interactive 3D India Fog Map */}
            <aside className="right-pane">
              <FogMap3D
                airports={activeAirports}
                originIcao={originIcao}
                hubIcao={hubIcao}
                destStation={destStation}
                hasNextStop={hasNextStop}
                leg1Mode={leg1Mode}
                leg2Mode={leg2Mode}
                decision={evalRes?.regretDecision.decision}
                showRoute={true}
                onSelectHub={selectCityAsHub}
              />
            </aside>
          </div>
        )}

        {/* ==================== TAB 2: ALL 29 CITIES DIRECTORY (7-DAY SCRUBBER) ==================== */}
        {tab === 'cities' && (
          <div className="fade-in">
            <div className="dir-toolbar">
              <div>
                <h1 style={{ margin: 0, fontSize: '1.45rem', letterSpacing: '-0.03em' }}>
                  India 7-Day Fog Board ({AIRPORTS.length} cities)
                </h1>
                <p style={{ margin: '3px 0 0', fontSize: '0.84rem', color: 'var(--ink-2)' }}>
                  Pick any day of the week to see visibility at {fmt12h(leg1ArrTime)} across India, or click a city to
                  plan your trip.
                </p>
              </div>
              <input
                type="text"
                className="dir-search"
                value={cityQuery}
                onChange={(e) => setCityQuery(e.target.value)}
                placeholder="Search city, state, or airport code (e.g. Varanasi, PAT)..."
              />
            </div>

            {forecast7d && forecast7d.days.length > 0 && (
              <div className="date-strip" style={{ maxWidth: 680, marginBottom: 16 }}>
                {forecast7d.days.map((d) => {
                  const isSelected = !replayMode && dayOffset === d.dayOffset;
                  return (
                    <button
                      key={d.dayOffset}
                      type="button"
                      className={`day-pill ${isSelected ? 'active' : ''}`}
                      onClick={() => handleSelectDay(d.dayOffset)}
                    >
                      <div className="day-pill-top">
                        <span>{d.dayLabel === 'Tomorrow' ? 'Tmrw' : d.dayLabel}</span>
                      </div>
                      <div className="day-pill-date tabular">
                        {d.shortDate} · {d.fogHubCount} fog
                      </div>
                    </button>
                  );
                })}
              </div>
            )}

            <div className="region-filters" style={{ marginBottom: 18 }}>
              {(['All', ...REGIONS] as const).map((reg) => (
                <button
                  key={reg}
                  className={`pill-btn ${regionFilter === reg ? 'replay' : ''}`}
                  style={
                    regionFilter === reg
                      ? { background: 'var(--ink)', borderColor: 'var(--ink)', color: '#fff' }
                      : undefined
                  }
                  onClick={() => setRegionFilter(reg)}
                >
                  {reg}
                </button>
              ))}
            </div>

            <div className="city-grid">
              {filteredCities.map((a) => {
                const wx = activeAirports[a.icao];
                const badge = fogBadge(wx);
                return (
                  <button key={a.icao} className="city-card" onClick={() => selectCityAsHub(a.icao)}>
                    <div className="city-card-top">
                      <span className="city-card-name">{a.city}</span>
                      <span className={`dot ${badge.dot}`} />
                    </div>
                    <div className="city-card-code mono">
                      {a.iata} · {a.icao} · {a.state}
                    </div>
                    <div className="city-card-meta">
                      <span>{badge.label}</span>
                      <strong className="tabular">{fmtVis(wx?.effectiveVisibilityMeters)}</strong>
                    </div>
                  </button>
                );
              })}
            </div>
          </div>
        )}

        {/* ==================== TAB 3: AWS & MATH ENGINE INSPECTOR ==================== */}
        {tab === 'engine' && evalRes && (
          <div className="fade-in">
            <div className="inspector-head">
              <div>
                <h1 style={{ margin: 0, fontSize: '1.45rem', letterSpacing: '-0.03em' }}>
                  AWS Strands Agents · AWS Cedar · Correlated Monte Carlo
                </h1>
                <p style={{ margin: '3px 0 0', fontSize: '0.84rem', color: 'var(--ink-2)' }}>
                  Live technical audit ({evalRes.itinerary.originIcao} → {evalRes.itinerary.hubIcao} ·{' '}
                  {hasNextStop ? `${leg1Mode} → ${leg2Mode}` : `Direct ${leg1Mode}`}
                  {!replayMode && activeDaySummary ? ` · ${activeDaySummary.date}` : ''}).
                </p>
              </div>
              <span className="mono" style={{ fontSize: '0.78rem', color: 'var(--ink-2)' }}>
                {evalRes.dataMode}
              </span>
            </div>

            <div className="inspector-grid">
              <section className="panel" style={{ marginBottom: 0 }}>
                <div className="panel-top">
                  <div>
                    <h2 className="panel-title">AWS Cedar Authorization Gate</h2>
                    <p className="panel-sub">{evalRes.cedarAudit.summary}</p>
                  </div>
                  <span
                    className={`status-badge ${
                      evalRes.cedarAudit.allowed ? 'status-HOLD' : 'status-SWITCH_NOW'
                    }`}
                  >
                    {evalRes.cedarAudit.decision}
                  </span>
                </div>

                <div className="btn-row">
                  <button
                    className={`secondary-btn ${simulateStale ? 'danger-on' : ''}`}
                    onClick={() => {
                      const next = !simulateStale;
                      setSimulateStale(next);
                      runEvaluate({ simulateStale: next });
                    }}
                  >
                    {simulateStale ? '✓ Stale METAR (60m)' : 'Test Stale METAR'}
                  </button>
                  <button
                    className={`secondary-btn ${simulateDuplicate ? 'danger-on' : ''}`}
                    onClick={() => {
                      const next = !simulateDuplicate;
                      setSimulateDuplicate(next);
                      runEvaluate({ simulateDuplicate: next });
                    }}
                  >
                    {simulateDuplicate ? '✓ Duplicate Alert' : 'Test Duplicate Alert'}
                  </button>
                  <button className="secondary-btn" onClick={() => setShowPolicy((v) => !v)}>
                    {showPolicy ? 'Hide .cedar' : 'View clearleg.cedar'}
                  </button>
                </div>

                <div className="code-view">
                  {`// ${evalRes.cedarAudit.engine} · Server Context\n${JSON.stringify(
                    evalRes.cedarAudit.contextEvaluated,
                    null,
                    2
                  )}`}
                </div>
                {showPolicy && cedarPolicyText && <div className="code-view">{cedarPolicyText}</div>}
              </section>

              <section className="panel" style={{ marginBottom: 0 }}>
                <div className="panel-top">
                  <div>
                    <h2 className="panel-title">AWS Strands Agents Trace</h2>
                    <p className="panel-sub">
                      Engine: <span className="mono">{evalRes.aiBrief?.briefEngine || 'standby'}</span> · Parser:{' '}
                      <span className="mono">{parserEngine || 'structured'}</span>
                    </p>
                  </div>
                </div>

                <div className="code-view">
                  {`// Live @tool Execution Trace\n${JSON.stringify(evalRes.aiBrief?.toolTrace || [], null, 2)}`}
                </div>

                {evalRes.hubWeather.rawMetar ? (
                  <div className="code-view">{`// Raw NOAA METAR\n${evalRes.hubWeather.rawMetar}`}</div>
                ) : (
                  <div className="code-view">
                    {`// Open-Meteo 7-Day Hourly Snapshot (${evalRes.hubWeather.icao})\n${JSON.stringify(
                      evalRes.hubWeather,
                      null,
                      2
                    )}`}
                  </div>
                )}
              </section>
            </div>

            <section className="panel">
              <div className="panel-top">
                <div>
                  <h2 className="panel-title">
                    Correlated Monte Carlo Slack Distribution ({evalRes.simulation.trials.toLocaleString()} trials)
                  </h2>
                  <p className="panel-sub">
                    Shared mesoscale fog shock Z_fog across{' '}
                    {hasNextStop ? 'both travel legs and transfer' : 'direct corridor travel'}.
                  </p>
                </div>
                <span className="mono" style={{ fontSize: '0.76rem', color: 'var(--ink-2)' }}>
                  P05 {evalRes.simulation.slackPercentiles.p05}m · P50 {evalRes.simulation.slackPercentiles.p50}m ·
                  P95 {evalRes.simulation.slackPercentiles.p95}m
                </span>
              </div>

              <div className="hist-wrap">
                {evalRes.simulation.histogram.map((bin, idx) => (
                  <div
                    key={idx}
                    className="hist-col"
                    title={`${bin.label}: ${bin.pct}% (${bin.count} trials)`}
                  >
                    <div
                      className={`hist-bar ${bin.isMissZone ? 'miss' : 'survive'}`}
                      style={{ height: `${Math.max(2, (bin.pct / maxHistPct) * 100)}%` }}
                    />
                  </div>
                ))}
              </div>
              <div className="hist-axis mono">
                <span>← Disrupted (&lt; {evalRes.simulation.boardingCutoffMin}m)</span>
                <span>0m slack</span>
                <span>Safe margin →</span>
              </div>

              <div className="metrics-row tabular">
                <div className="metric-cell">
                  <div className="metric-k">Risk</div>
                  <div className="metric-v mono">{evalRes.simulation.pMissPct}%</div>
                </div>
                <div className="metric-cell">
                  <div className="metric-k">Expected Hold Loss</div>
                  <div className="metric-v mono">
                    ₹{evalRes.regretDecision.effectiveHoldCostInr.toLocaleString()}
                  </div>
                </div>
                <div className="metric-cell">
                  <div className="metric-k">Switch Cost</div>
                  <div className="metric-v mono">₹{evalRes.regretDecision.switchCostInr.toLocaleString()}</div>
                </div>
                <div className="metric-cell">
                  <div className="metric-k">Telemetry Age</div>
                  <div className="metric-v mono">{evalRes.regretDecision.stalenessMinutes}m</div>
                </div>
              </div>
            </section>

            <section className="panel">
              <div className="panel-top">
                <div>
                  <h2 className="panel-title">Durable Watchdog Idempotency Proof</h2>
                  <p className="panel-sub">
                    Mirrors <code className="mono">statemachine/watchdog.asl.json</code> &amp;{' '}
                    <code className="mono">template.yaml</code>
                  </p>
                </div>
                <button
                  className="primary-btn"
                  onClick={handleStartWatchdog}
                  disabled={watchdog?.executionStatus === 'RUNNING'}
                >
                  {watchdog?.executionStatus === 'RUNNING' ? 'Running...' : 'Run 3-Step Proof'}
                </button>
              </div>

              {watchdog ? (
                <div className="code-view">
                  {JSON.stringify(
                    {
                      tripId: watchdog.tripId,
                      status: watchdog.executionStatus,
                      alertSentAt: watchdog.alertSentAt,
                      checks: watchdog.checks,
                    },
                    null,
                    2
                  )}
                </div>
              ) : (
                <p style={{ margin: 0, fontSize: '0.84rem', color: 'var(--ink-2)' }}>
                  Run this on any high-risk fog scenario to verify Step 1 dispatches an alert and Steps 2–3 are
                  blocked by Cedar&apos;s <code className="mono">forbid-duplicate-alert</code> rule.
                </p>
              )}
            </section>
          </div>
        )}
      </main>
    </div>
  );
}
