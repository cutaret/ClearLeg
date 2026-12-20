import { useEffect, useMemo, useRef, useState } from 'react';
import * as maplibregl from 'maplibre-gl';
import 'maplibre-gl/dist/maplibre-gl.css';
import maplibreWorkerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url';
import type { AirportWeather } from './types';
import { AIRPORTS, AIRPORT_MAP, STATION_MAP, type TransportMode } from './cities';

maplibregl.setWorkerUrl(maplibreWorkerUrl);

type GeoJSONInput = Parameters<maplibregl.GeoJSONSource['setData']>[0];

const POSITRON_STYLE = 'https://basemaps.cartocdn.com/gl/positron-gl-style/style.json';
const EASE_OUT_CUBIC = (t: number) => 1 - Math.pow(1 - t, 3);

const MODE_SHORT: Record<TransportMode, string> = {
  FLIGHT: 'Flight',
  TRAIN: 'Train',
  CAR: 'Car',
  TWO_WHEELER: '2-Wheeler',
};

function makeCircleRing(lon: number, lat: number, radiusKm: number, steps = 36): [number, number][] {
  const coords: [number, number][] = [];
  const latRad = (lat * Math.PI) / 180;
  const dLat = radiusKm / 111.32;
  const dLon = radiusKm / (111.32 * Math.max(0.2, Math.cos(latRad)));
  for (let i = 0; i <= steps; i++) {
    const theta = (i / steps) * 2 * Math.PI;
    coords.push([lon + dLon * Math.cos(theta), lat + dLat * Math.sin(theta)]);
  }
  return coords;
}

function makeCurvedArc(
  from: [number, number],
  to: [number, number],
  bend = 0.14,
  steps = 44
): [number, number][] {
  const mx = (from[0] + to[0]) / 2;
  const my = (from[1] + to[1]) / 2;
  const dx = to[0] - from[0];
  const dy = to[1] - from[1];
  const cx = mx - dy * bend;
  const cy = my + dx * bend;

  const pts: [number, number][] = [];
  for (let i = 0; i <= steps; i++) {
    const t = i / steps;
    const inv = 1 - t;
    pts.push([
      inv * inv * from[0] + 2 * inv * t * cx + t * t * to[0],
      inv * inv * from[1] + 2 * inv * t * cy + t * t * to[1],
    ]);
  }
  return pts;
}

function fogVisuals(wx?: AirportWeather): {
  color: string;
  dotClass: string;
  outerKm: number;
  innerKm: number;
  outerH: number;
  innerH: number;
  hasLive: boolean;
} {
  if (!wx) {
    return {
      color: '#94a3b8',
      dotClass: 'dot-slate',
      outerKm: 28,
      innerKm: 12,
      outerH: 0,
      innerH: 0,
      hasLive: false,
    };
  }
  const r = wx.regime || '';
  if (r.includes('CAT_IIIB') || r.includes('CAT_III') || r.includes('CAT_II')) {
    const severe = r.includes('CAT_IIIB');
    return {
      color: '#e11d48',
      dotClass: 'dot-red',
      outerKm: severe ? 115 : 95,
      innerKm: severe ? 58 : 48,
      outerH: severe ? 38000 : 28000,
      innerH: severe ? 135000 : 95000,
      hasLive: true,
    };
  }
  if (r.includes('LVP') || r.includes('MIST') || r === 'UNKNOWN') {
    return {
      color: '#d97706',
      dotClass: 'dot-amber',
      outerKm: 80,
      innerKm: 40,
      outerH: 18000,
      innerH: 55000,
      hasLive: true,
    };
  }
  return {
    color: '#10b981',
    dotClass: 'dot-green',
    outerKm: 42,
    innerKm: 20,
    outerH: 3000,
    innerH: 9000,
    hasLive: true,
  };
}

function fmtVisShort(m?: number | null): string {
  if (m === null || m === undefined) return '';
  return m >= 1000 ? `${(m / 1000).toFixed(1).replace(/\.0$/, '')}km` : `${m}m`;
}

interface FogMap3DProps {
  airports: Record<string, AirportWeather>;
  originIcao: string;
  hubIcao: string;
  destStation: string;
  hasNextStop: boolean;
  leg1Mode: TransportMode;
  leg2Mode: TransportMode;
  decision?: 'HOLD' | 'WATCH' | 'SWITCH_NOW';
  showRoute: boolean;
  onSelectHub: (icao: string) => void;
}

export default function FogMap3D({
  airports,
  originIcao,
  hubIcao,
  destStation,
  hasNextStop,
  leg1Mode,
  leg2Mode,
  decision,
  showRoute,
  onSelectHub,
}: FogMap3DProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const styleReadyRef = useRef(false);
  const markersRef = useRef<maplibregl.Marker[]>([]);
  const onSelectHubRef = useRef(onSelectHub);
  onSelectHubRef.current = onSelectHub;

  const [is3D, setIs3D] = useState(true);
  const [viewScope, setViewScope] = useState<'route' | 'india'>('route');
  const [searchText, setSearchText] = useState('');
  const [searchOpen, setSearchOpen] = useState(false);

  const searchMatches = useMemo(() => {
    const q = searchText.trim().toLowerCase();
    if (!q) return AIRPORTS.slice(0, 8);
    return AIRPORTS.filter(
      (a) =>
        a.city.toLowerCase().includes(q) ||
        a.iata.toLowerCase().includes(q) ||
        a.icao.toLowerCase().includes(q) ||
        a.state.toLowerCase().includes(q)
    ).slice(0, 8);
  }, [searchText]);

  const frameCamera = (map: maplibregl.Map, pitched: boolean, scope: 'route' | 'india' = viewScope) => {
    const pitch = pitched ? 50 : 0;
    const bearing = pitched ? -10 : 0;

    if (scope === 'route' && showRoute && AIRPORT_MAP[originIcao] && AIRPORT_MAP[hubIcao]) {
      const bounds = new maplibregl.LngLatBounds();
      bounds.extend(AIRPORT_MAP[originIcao].coords);
      bounds.extend(AIRPORT_MAP[hubIcao].coords);
      if (hasNextStop && STATION_MAP[destStation]) {
        bounds.extend(STATION_MAP[destStation].coords);
      }
      map.fitBounds(bounds, {
        padding: { top: 82, bottom: 72, left: 72, right: 72 },
        pitch,
        bearing,
        maxZoom: 6.4,
        duration: 900,
        easing: EASE_OUT_CUBIC,
      });
    } else {
      map.easeTo({
        center: [79.0, 23.6],
        zoom: 4.15,
        pitch,
        bearing,
        duration: 900,
        easing: EASE_OUT_CUBIC,
      });
    }
  };

  useEffect(() => {
    if (!containerRef.current) return;

    const map = new maplibregl.Map({
      container: containerRef.current,
      style: POSITRON_STYLE,
      center: [79.0, 23.6],
      zoom: 4.15,
      minZoom: 3.4,
      maxZoom: 10.5,
      pitch: 50,
      maxPitch: 62,
      bearing: -10,
      cooperativeGestures: true,
      renderWorldCopies: false,
      attributionControl: false,
    });

    map.scrollZoom.setWheelZoomRate(1 / 650);
    map.scrollZoom.setZoomRate(1 / 120);
    map.addControl(new maplibregl.AttributionControl({ compact: true }), 'bottom-right');

    map.on('load', () => {
      styleReadyRef.current = true;
      const emptyFC: GeoJSONInput = { type: 'FeatureCollection', features: [] };

      map.addSource('fog-outer', { type: 'geojson', data: emptyFC });
      map.addSource('fog-inner', { type: 'geojson', data: emptyFC });
      map.addSource('route-leg1', { type: 'geojson', data: emptyFC });
      map.addSource('route-leg2', { type: 'geojson', data: emptyFC });
      map.addSource('all-cities', { type: 'geojson', data: emptyFC });

      map.addLayer({
        id: 'fog-outer-3d',
        type: 'fill-extrusion',
        source: 'fog-outer',
        paint: {
          'fill-extrusion-color': ['get', 'color'],
          'fill-extrusion-height': ['get', 'height'],
          'fill-extrusion-base': 0,
          'fill-extrusion-opacity': 0.15,
        },
      });

      map.addLayer({
        id: 'fog-inner-3d',
        type: 'fill-extrusion',
        source: 'fog-inner',
        paint: {
          'fill-extrusion-color': ['get', 'color'],
          'fill-extrusion-height': ['get', 'height'],
          'fill-extrusion-base': 0,
          'fill-extrusion-opacity': 0.34,
        },
      });

      map.addLayer({
        id: 'route-leg1-halo',
        type: 'line',
        source: 'route-leg1',
        layout: { 'line-cap': 'round', 'line-join': 'round' },
        paint: { 'line-color': '#ffffff', 'line-width': 6, 'line-opacity': 0.85 },
      });

      map.addLayer({
        id: 'route-leg1-line',
        type: 'line',
        source: 'route-leg1',
        layout: { 'line-cap': 'round', 'line-join': 'round' },
        paint: { 'line-color': ['get', 'color'], 'line-width': 2.8 },
      });

      map.addLayer({
        id: 'route-leg2-line',
        type: 'line',
        source: 'route-leg2',
        layout: { 'line-cap': 'round', 'line-join': 'round' },
        paint: { 'line-color': '#52525b', 'line-width': 2.3, 'line-dasharray': [2.2, 2.2] },
      });

      map.addLayer({
        id: 'city-dots',
        type: 'circle',
        source: 'all-cities',
        paint: {
          'circle-radius': ['case', ['==', ['get', 'active'], 1], 7, 5.2],
          'circle-color': ['get', 'color'],
          'circle-stroke-color': '#ffffff',
          'circle-stroke-width': 2,
        },
      });

      map.addLayer({
        id: 'city-labels',
        type: 'symbol',
        source: 'all-cities',
        layout: {
          'text-field': ['get', 'label'],
          'text-size': 11.5,
          'text-offset': [0, 1.15],
          'text-anchor': 'top',
          'text-optional': true,
        },
        paint: {
          'text-color': '#18181b',
          'text-halo-color': '#ffffff',
          'text-halo-width': 1.5,
        },
      });

      map.on('mouseenter', 'city-dots', () => {
        map.getCanvas().style.cursor = 'pointer';
      });
      map.on('mouseleave', 'city-dots', () => {
        map.getCanvas().style.cursor = '';
      });
      map.on('click', 'city-dots', (e) => {
        const icao = e.features?.[0]?.properties?.icao;
        if (typeof icao === 'string') {
          onSelectHubRef.current(icao);
        }
      });

      frameCamera(map, true, 'route');
    });

    mapRef.current = map;

    return () => {
      markersRef.current.forEach((m) => m.remove());
      markersRef.current = [];
      styleReadyRef.current = false;
      map.remove();
      mapRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;

    const syncLayers = () => {
      if (!styleReadyRef.current) return;

      const outerFeatures = [];
      const innerFeatures = [];
      const cityFeatures = [];

      for (const a of AIRPORTS) {
        const wx = airports[a.icao];
        const vis = fogVisuals(wx);
        const visTxt = fmtVisShort(wx?.effectiveVisibilityMeters);

        cityFeatures.push({
          type: 'Feature' as const,
          properties: {
            icao: a.icao,
            color: vis.color,
            active: a.icao === hubIcao ? 1 : 0,
            label: visTxt ? `${a.city} · ${visTxt}` : a.city,
          },
          geometry: { type: 'Point' as const, coordinates: a.coords },
        });

        if (vis.hasLive) {
          outerFeatures.push({
            type: 'Feature' as const,
            properties: { color: vis.color, height: vis.outerH },
            geometry: {
              type: 'Polygon' as const,
              coordinates: [makeCircleRing(a.coords[0], a.coords[1], vis.outerKm)],
            },
          });
          innerFeatures.push({
            type: 'Feature' as const,
            properties: { color: vis.color, height: vis.innerH },
            geometry: {
              type: 'Polygon' as const,
              coordinates: [makeCircleRing(a.coords[0], a.coords[1], vis.innerKm)],
            },
          });
        }
      }

      (map.getSource('all-cities') as maplibregl.GeoJSONSource | undefined)?.setData({
        type: 'FeatureCollection',
        features: cityFeatures,
      });
      (map.getSource('fog-outer') as maplibregl.GeoJSONSource | undefined)?.setData({
        type: 'FeatureCollection',
        features: outerFeatures,
      });
      (map.getSource('fog-inner') as maplibregl.GeoJSONSource | undefined)?.setData({
        type: 'FeatureCollection',
        features: innerFeatures,
      });

      const leg1Features = [];
      const leg2Features = [];

      const orig = AIRPORT_MAP[originIcao];
      const hub = AIRPORT_MAP[hubIcao];
      const dest = STATION_MAP[destStation];

      if (showRoute && orig && hub) {
        const lineColor =
          decision === 'SWITCH_NOW' ? '#e11d48' : decision === 'WATCH' ? '#d97706' : '#09090b';
        const leg1Bend = leg1Mode === 'FLIGHT' ? 0.14 : 0.04;

        leg1Features.push({
          type: 'Feature' as const,
          properties: { color: lineColor },
          geometry: {
            type: 'LineString' as const,
            coordinates: makeCurvedArc(orig.coords, hub.coords, leg1Bend),
          },
        });

        if (hasNextStop && dest) {
          const dist = Math.hypot(dest.coords[0] - hub.coords[0], dest.coords[1] - hub.coords[1]);
          if (dist > 0.15) {
            leg2Features.push({
              type: 'Feature' as const,
              properties: {},
              geometry: {
                type: 'LineString' as const,
                coordinates: makeCurvedArc(hub.coords, dest.coords, leg2Mode === 'FLIGHT' ? 0.12 : 0.05),
              },
            });
          }
        }
      }

      (map.getSource('route-leg1') as maplibregl.GeoJSONSource | undefined)?.setData({
        type: 'FeatureCollection',
        features: leg1Features,
      });
      (map.getSource('route-leg2') as maplibregl.GeoJSONSource | undefined)?.setData({
        type: 'FeatureCollection',
        features: leg2Features,
      });

      markersRef.current.forEach((m) => m.remove());
      markersRef.current = [];

      const addPin = (
        coords: [number, number],
        label: string,
        sub: string,
        dotClass: string,
        emphasized = false
      ) => {
        const el = document.createElement('div');
        el.className = `map-pin ${emphasized ? 'map-pin-active' : ''}`;
        el.innerHTML = `<span class="dot ${dotClass}"></span><span>${label}</span>${
          sub ? `<span class="map-pin-sub">${sub}</span>` : ''
        }`;
        const marker = new maplibregl.Marker({ element: el, anchor: 'bottom' }).setLngLat(coords).addTo(map);
        markersRef.current.push(marker);
      };

      if (showRoute && orig) {
        addPin(orig.coords, orig.city, MODE_SHORT[leg1Mode], 'dot-green', false);
      }
      if (hub) {
        const wx = airports[hub.icao];
        const vis = fogVisuals(wx);
        const visTxt = fmtVisShort(wx?.effectiveVisibilityMeters);
        const hubSub = hasNextStop ? visTxt || hub.iata : visTxt ? `Dest · ${visTxt}` : 'Destination';
        addPin(hub.coords, hub.city, hubSub, vis.dotClass, true);
      }
      if (showRoute && hasNextStop && dest && hub) {
        const dist = Math.hypot(dest.coords[0] - hub.coords[0], dest.coords[1] - hub.coords[1]);
        if (dist > 0.15) {
          addPin(dest.coords, dest.city, MODE_SHORT[leg2Mode], 'dot-green', false);
        }
      }

      frameCamera(map, is3D, viewScope);
    };

    if (styleReadyRef.current) {
      syncLayers();
    } else {
      map.once('load', syncLayers);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [airports, originIcao, hubIcao, destStation, hasNextStop, leg1Mode, leg2Mode, decision, showRoute, viewScope]);

  const toggleTilt = () => {
    const next = !is3D;
    setIs3D(next);
    if (mapRef.current) frameCamera(mapRef.current, next, viewScope);
  };

  const toggleScope = () => {
    const next = viewScope === 'route' ? 'india' : 'route';
    setViewScope(next);
    if (mapRef.current) frameCamera(mapRef.current, is3D, next);
  };

  const smoothZoom = (dir: 'in' | 'out') => {
    const map = mapRef.current;
    if (!map) return;
    if (dir === 'in') map.zoomIn({ duration: 420, easing: EASE_OUT_CUBIC });
    else map.zoomOut({ duration: 420, easing: EASE_OUT_CUBIC });
  };

  const pickSearchCity = (icao: string) => {
    setSearchText('');
    setSearchOpen(false);
    onSelectHub(icao);
    const pt = AIRPORT_MAP[icao]?.coords;
    if (pt && mapRef.current) {
      mapRef.current.easeTo({
        center: pt,
        zoom: 6.0,
        pitch: is3D ? 52 : 0,
        duration: 850,
        easing: EASE_OUT_CUBIC,
      });
    }
  };

  return (
    <div className="map-shell map-sticky-canvas">
      <div ref={containerRef} className="map-canvas map-full" />

      <div className="map-search-wrap">
        <input
          type="text"
          className="map-search-input"
          value={searchText}
          onFocus={() => setSearchOpen(true)}
          onBlur={() => setTimeout(() => setSearchOpen(false), 160)}
          onChange={(e) => {
            setSearchText(e.target.value);
            setSearchOpen(true);
          }}
          placeholder="Jump to any of 29 Indian cities..."
        />
        {searchOpen && (
          <div className="map-search-menu">
            {searchMatches.map((a) => {
              const wx = airports[a.icao];
              const vis = fogVisuals(wx);
              return (
                <button
                  key={a.icao}
                  type="button"
                  className="map-search-item"
                  onMouseDown={() => pickSearchCity(a.icao)}
                >
                  <span style={{ display: 'inline-flex', alignItems: 'center', gap: 8 }}>
                    <span className={`dot ${vis.dotClass}`} />
                    <strong>{a.city}</strong>
                    <span style={{ color: 'var(--ink-3)', fontSize: '0.74rem' }}>{a.iata}</span>
                  </span>
                  <span className="tabular" style={{ fontSize: '0.75rem', color: 'var(--ink-2)' }}>
                    {fmtVisShort(wx?.effectiveVisibilityMeters) || a.region}
                  </span>
                </button>
              );
            })}
          </div>
        )}
      </div>

      <div className="map-controls">
        <button type="button" className="map-ctrl-btn" onClick={toggleScope}>
          {viewScope === 'route' ? 'All India' : 'My Route'}
        </button>
        <button type="button" className="map-ctrl-btn" onClick={() => smoothZoom('in')} aria-label="Zoom in">
          +
        </button>
        <button type="button" className="map-ctrl-btn" onClick={() => smoothZoom('out')} aria-label="Zoom out">
          −
        </button>
        <button type="button" className="map-ctrl-btn" onClick={toggleTilt}>
          {is3D ? '3D' : '2D'}
        </button>
      </div>

      <div className="map-legend">
        <span className="legend-item">
          <span className="dot dot-green" /> Clear
        </span>
        <span className="legend-item">
          <span className="dot dot-amber" /> Low vis
        </span>
        <span className="legend-item">
          <span className="dot dot-red" /> Dense fog
        </span>
        <span className="legend-hint">Click any dot to inspect city</span>
      </div>
    </div>
  );
}
