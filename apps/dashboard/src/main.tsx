import React, { useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import './style.css';

type State = 'IDLE' | 'READY' | 'RUNNING' | 'PAUSED' | 'STOPPED' | 'ARRIVED' | 'ERROR';
type Session = { id: string; state: State; latitude: number; longitude: number;
  heading_degrees: number; speed_kmh: number; source: 'simulated'; road_clear: boolean };
const api = import.meta.env.VITE_API_URL || 'http://localhost:8000';

function App() {
  const [session, setSession] = useState<Session | null>(null);
  const [error, setError] = useState('');
  const [connected, setConnected] = useState(false);

  useEffect(() => {
    if (!session) return;
    const ws = new WebSocket(`${api.replace(/^http/, 'ws')}/ws/sessions/${session.id}`);
    ws.onopen = () => setConnected(true);
    ws.onclose = () => setConnected(false);
    ws.onerror = () => setError('Telemetry connection failed');
    ws.onmessage = (event) => {
      try {
        const message = JSON.parse(event.data) as { type: string; session: Session };
        if (message.type === 'telemetry' && message.session.id === session.id) setSession(message.session);
      } catch { setError('Invalid telemetry message'); }
    };
    return () => ws.close();
  }, [session?.id]);

  async function request(path: string) {
    setError('');
    try {
      const response = await fetch(`${api}${path}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: path === '/api/sessions' ? '{}' : undefined });
      if (!response.ok) {
        const body = await response.json();
        throw new Error(body.detail || `Request failed: ${response.status}`);
      }
      setSession(await response.json() as Session);
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Request failed'); }
  }

  return <main>
    <header><h1>AutoDrive SL</h1><span>Simulation only</span></header>
    <section className="panel">
      <h2>Mock journey</h2>
      <p>Telemetry: {connected ? 'connected' : 'disconnected'} · Source: {session?.source ?? 'none'}</p>
      <div className="controls">
        <button onClick={() => request('/api/sessions')}>New session</button>
        <button disabled={!session || !['READY','PAUSED'].includes(session.state)} onClick={() => request(`/api/sessions/${session!.id}/start`)}>Start</button>
        <button disabled={session?.state !== 'RUNNING'} onClick={() => request(`/api/sessions/${session!.id}/pause`)}>Pause</button>
        <button disabled={!session || !['READY','RUNNING','PAUSED'].includes(session.state)} onClick={() => request(`/api/sessions/${session!.id}/stop`)}>Stop</button>
      </div>
      {error && <p role="alert" className="error">{error}</p>}
      {session && <dl>
        <dt>Status</dt><dd>{session.state}</dd>
        <dt>Speed</dt><dd>{session.speed_kmh.toFixed(1)} km/h</dd>
        <dt>Position</dt><dd>{session.latitude.toFixed(6)}, {session.longitude.toFixed(6)}</dd>
        <dt>Heading</dt><dd>{session.heading_degrees.toFixed(0)}°</dd>
        <dt>Road clear</dt><dd>{session.road_clear ? 'Yes' : 'Unknown'}</dd>
      </dl>}
    </section>
  </main>;
}

createRoot(document.getElementById('root')!).render(<React.StrictMode><App /></React.StrictMode>);
