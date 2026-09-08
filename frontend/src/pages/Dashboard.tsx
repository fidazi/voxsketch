import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { SessionCard } from "../components/SessionCard";
import { sessionApi } from "../services/api";
import type { FacialSession } from "../types/session";

export function Dashboard() {
  const navigate = useNavigate();
  const [sessions, setSessions] = useState<FacialSession[]>([]);
  const [loading, setLoading] = useState(true);
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadSessions = useCallback(async () => {
    try {
      setError(null);
      setSessions(await sessionApi.list());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to load sessions");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => void loadSessions(), [loadSessions]);

  async function createSession() {
    try {
      setCreating(true);
      setError(null);
      const created = await sessionApi.create();
      setSessions((current) => [created, ...current]);
      navigate(`/sessions/${created.id}/voice`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to create session");
    } finally {
      setCreating(false);
    }
  }

  return (
    <main>
      <header className="topbar">
        <a className="brand" href="/" aria-label="VoxSketch home">
          <span className="brand-mark">V</span>
          <span>VOXSKETCH<small>FORENSIC COMPOSITE SYSTEM</small></span>
        </a>
        <span className="phase-badge">Initial composite · 30% phase</span>
      </header>

      <section className="hero">
        <div>
          <span className="eyebrow">WITNESS WORKSPACE</span>
          <h1>Build a face from<br /><em>a remembered voice.</em></h1>
          <p>Record a witness description, review the transcript and facial attributes, then generate an initial facial composite.</p>
        </div>
        <button className="primary-button" onClick={createSession} disabled={creating}>
          <span>+</span>{creating ? "Creating…" : "Create new session"}
        </button>
      </section>

      <section className="workspace">
        <div className="section-heading">
          <div><span className="eyebrow">SESSION REGISTER</span><h2>Recent sessions</h2></div>
          <button className="text-button" onClick={loadSessions}>Refresh</button>
        </div>
        {error && <div className="alert" role="alert">{error}. Is the backend running?</div>}
        {loading ? <p className="empty">Loading sessions…</p> : sessions.length === 0 ? (
          <div className="empty"><span>◌</span><h3>No sessions yet</h3><p>Create the first witness session to begin.</p></div>
        ) : <div className="session-grid">{sessions.map((session) => <SessionCard key={session.id} session={session} />)}</div>}
      </section>
    </main>
  );
}

