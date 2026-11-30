import React, { useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { MapView, type Coordinate } from './MapView';
import './style.css';

type State = 'IDLE' | 'READY' | 'RUNNING' | 'PAUSED' | 'STOPPED' | 'ARRIVED' | 'ERROR';
type Session = { id: string; state: State; latitude: number; longitude: number;
  heading_degrees: number; speed_kmh: number; source: 'simulated'; road_clear: boolean;
  route_id: string | null; remaining_distance_m: number | null; remaining_duration_s: number | null };
type Route = { id: string; coordinates: Coordinate[]; distance_m: number; duration_s: number;
  provider: string; road_validated: boolean; traffic_side: 'left' };
type Location = { name: string; latitude: number; longitude: number; source: string };
const api = import.meta.env.VITE_API_URL || 'http://localhost:8000';
const km = (metres: number) => `${(metres / 1000).toFixed(2)} km`;
const minutes = (seconds: number) => `${Math.ceil(seconds / 60)} min`;

function App() {
  const [session, setSession] = useState<Session | null>(null);
  const [route, setRoute] = useState<Route | null>(null);
  const [destination, setDestination] = useState<Coordinate | undefined>();
  const [query, setQuery] = useState('');
  const [locations, setLocations] = useState<Location[]>([]);
  const [error, setError] = useState('');
  const [connected, setConnected] = useState(false);
  const [follow, setFollow] = useState(true);

  useEffect(() => {
    if (!session) return;
    const ws = new WebSocket(`${api.replace(/^http/, 'ws')}/ws/sessions/${session.id}`);
    ws.onopen = () => setConnected(true);
    ws.onclose = () => setConnected(false);
    ws.onerror = () => setError('Telemetry connection failed');
    ws.onmessage = event => {
      try {
        const message = JSON.parse(event.data) as { type: string; session: Session };
        if (message.type === 'telemetry' && message.session.id === session.id) setSession(message.session);
      } catch { setError('Invalid telemetry message'); }
    };
    return () => ws.close();
  }, [session?.id]);

  async function post<T>(path: string, body?: object): Promise<T> {
    const response = await fetch(`${api}${path}`, { method: 'POST',
      headers: { 'Content-Type': 'application/json' }, body: body ? JSON.stringify(body) : undefined });
    if (!response.ok) {
      const payload = await response.json();
      throw new Error(payload.detail || `Request failed: ${response.status}`);
    }
    return await response.json() as T;
  }

  async function action(name: 'start' | 'pause' | 'stop' | 'new') {
    setError('');
    try {
      if (name === 'new') {
        const created = await post<Session>('/api/sessions', {});
        setRoute(null); setDestination(undefined); setSession(created);
      } else if (session) setSession(await post<Session>(`/api/sessions/${session.id}/${name}`));
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Request failed'); }
  }

  async function search() {
    setError('');
    try {
      const response = await fetch(`${api}/api/locations/search?q=${encodeURIComponent(query)}`);
      if (!response.ok) throw new Error('Location search failed');
      setLocations(await response.json() as Location[]);
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Search failed'); }
  }

  async function plan() {
    if (!session || !destination) return;
    setError('');
    try {
      const planned = await post<Route>('/api/routes/plan', {
        session_id: session.id, destination_latitude: destination[1],
        destination_longitude: destination[0],
      });
      setRoute(planned);
      const response = await fetch(`${api}/api/sessions/${session.id}`);
      if (response.ok) setSession(await response.json() as Session);
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Routing failed'); }
  }

  const vehicle: Coordinate | undefined = session ? [session.longitude, session.latitude] : undefined;
  const canPlan = !!session && ['READY', 'PAUSED'].includes(session.state);
  return <main>
    <header><h1>AutoDrive SL</h1><span>Simulation only</span></header>
    <div className="layout">
      <section className="panel map-panel">
        <MapView vehicle={vehicle} destination={destination} route={route?.coordinates}
          follow={follow} onDestination={coordinate => {
            if (canPlan) { setDestination(coordinate); setRoute(null); }
          }} />
        <div className="map-footer"><a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">© OpenStreetMap contributors</a>
          <label><input type="checkbox" checked={follow} onChange={event => setFollow(event.target.checked)} /> Follow vehicle</label></div>
      </section>
      <section className="panel details">
        <h2>Mock journey</h2>
        <p>Telemetry: {connected ? 'connected' : 'disconnected'} · Source: {session?.source ?? 'none'}</p>
        <div className="controls">
          <button onClick={() => action('new')}>New session</button>
          <button disabled={!session || !['READY','PAUSED'].includes(session.state) || (!!destination && !route)} onClick={() => action('start')}>Start</button>
          <button disabled={session?.state !== 'RUNNING'} onClick={() => action('pause')}>Pause</button>
          <button disabled={!session || !['READY','RUNNING','PAUSED'].includes(session.state)} onClick={() => action('stop')}>Stop</button>
        </div>
        <h3>Destination</h3>
        <div className="search"><input aria-label="Search Sri Lankan locations" value={query}
          onChange={event => setQuery(event.target.value)} placeholder="Search Colombo, Kandy…" />
          <button disabled={query.trim().length < 2} onClick={search}>Search</button></div>
        {locations.map(place => <button className="place" disabled={!canPlan} key={place.name} onClick={() => {
          setDestination([place.longitude, place.latitude]); setRoute(null); setLocations([]);
        }}>{place.name} <small>({place.source})</small></button>)}
        <p>{destination ? `Selected: ${destination[1].toFixed(5)}, ${destination[0].toFixed(5)}` : 'Click the map or choose a search result.'}</p>
        <button disabled={!canPlan || !destination} onClick={plan}>Plan route</button>
        {error && <p role="alert" className="error">{error}</p>}
        {route && <div className="route-summary">
          <h3>Route {route.road_validated ? '(OSRM road route)' : '(synthetic mock)'}</h3>
          <p>Distance: {km(route.distance_m)} · ETA: {minutes(route.duration_s)}</p>
          <p>Remaining: {km(session?.remaining_distance_m ?? route.distance_m)} · {minutes(session?.remaining_duration_s ?? route.duration_s)}</p>
          <p>Traffic side: {route.traffic_side}</p>
        </div>}
        {session && <dl>
          <dt>Status</dt><dd>{session.state}</dd>
          <dt>Speed</dt><dd>{session.speed_kmh.toFixed(1)} km/h</dd>
          <dt>GPS</dt><dd>{session.latitude.toFixed(6)}, {session.longitude.toFixed(6)}</dd>
          <dt>Heading</dt><dd>{session.heading_degrees.toFixed(0)}°</dd>
          <dt>Road clear</dt><dd>{session.road_clear ? 'Yes' : 'Unknown'}</dd>
        </dl>}
      </section>
    </div>
  </main>;
}

createRoot(document.getElementById('root')!).render(<React.StrictMode><App /></React.StrictMode>);
