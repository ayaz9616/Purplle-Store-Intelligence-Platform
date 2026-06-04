'use client';

import { useEffect, useMemo, useState } from 'react';

type DebugPayload = {
  store_id?: string | null;
  recent_events: Array<{
    visitor_id: string;
    event_type: string;
    confidence: number;
    timestamp: string;
    zone_id?: string | null;
    camera_id?: string;
    is_staff?: boolean;
    dwell_ms?: number;
  }>;
  low_confidence_count: number;
  event_validation_errors: Array<Record<string, unknown>>;
  latest_pipeline_run?: {
    task_id: string;
    status: 'pending' | 'running' | 'completed' | 'failed';
    message: string;
    events_generated?: number | null;
    source?: string | null;
    elapsed_seconds?: number | null;
    events_per_second?: number | null;
  } | null;
  artifacts: { debug_video_path: string; events_jsonl_path?: string };
};

function formatTimestamp(value?: string | null) {
  if (!value) return 'Not available';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return 'Not available';
  return date.toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' });
}

function formatDuration(value?: number | null) {
  if (value === null || value === undefined) return 'Not available';
  if (value < 60) return `${Math.max(1, Math.round(value))} sec`;
  const minutes = Math.floor(value / 60);
  const seconds = Math.round(value % 60);
  return seconds > 0 ? `${minutes} min ${seconds} sec` : `${minutes} min`;
}

export default function AdminDebugPage() {
  const apiBase = useMemo(() => process.env.NEXT_PUBLIC_API_URL ?? 'http://localhost:8000', []);
  const [payload, setPayload] = useState<DebugPayload | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  async function load() {
    setLoading(true);
    try {
      const result = await fetch(`${apiBase}/admin/debug?store_id=ST1008`).then((r) => r.json());
      setPayload(result);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  async function seedDemo() {
    setMessage('Seeding demo events...');
    const response = await fetch(`${apiBase}/admin/seed-demo`, { method: 'POST' }).then((r) => r.json());
    setMessage(`Accepted ${response.accepted}, duplicates ${response.duplicate}`);
    await load();
  }

  return (
    <main className="admin-shell">
      <section className="card admin-hero">
        <div className="admin-hero-copy">
          <p className="eyebrow">Reviewer Debug Surface</p>
          <h1>Admin Event Explorer</h1>
          <p className="hero-copy">
            This page proves the dashboard is backed by real event data. It exposes pipeline status, validation details,
            and a live preview of the most recent CCTV-derived events.
          </p>
          <div className="hero-pills">
            <span>Pipeline evidence</span>
            <span>Event validation</span>
            <span>Artifact trace</span>
          </div>
        </div>

        <div className="admin-hero-actions">
          <button className="action-button" onClick={seedDemo}>
            Seed Demo Events
          </button>
          {message ? <p className="muted">{message}</p> : null}
          <div className="summary-note admin-note">
            <strong>Internal use</strong>
            <p>Everything here is reviewer-facing and stays within the dashboard.</p>
          </div>
        </div>
      </section>

      <section className="admin-metrics">
        <article className="card admin-metric">
          <span className="summary-label">Recent events</span>
          <strong>{payload?.recent_events?.length ?? 0}</strong>
        </article>
        <article className="card admin-metric">
          <span className="summary-label">Low confidence</span>
          <strong>{payload?.low_confidence_count ?? 0}</strong>
        </article>
        <article className="card admin-metric">
          <span className="summary-label">Validation errors</span>
          <strong>{payload?.event_validation_errors?.length ?? 0}</strong>
        </article>
        <article className="card admin-metric">
          <span className="summary-label">Store</span>
          <strong>{payload?.store_id ?? 'ST1008'}</strong>
        </article>
      </section>

      <section className="admin-grid">
        <section className="card admin-panel">
          <div className="panel-head">
            <div>
              <h2>Pipeline snapshot</h2>
              <p className="card-subtitle">Latest run, generated events, and artifact pointers.</p>
            </div>
          </div>
          <div className="admin-summary-grid">
            <div className="summary-item">
              <span className="summary-label">Latest run</span>
              <span className="summary-value">{payload?.latest_pipeline_run?.status?.toUpperCase() ?? 'WAITING'}</span>
            </div>
            <div className="summary-item">
              <span className="summary-label">Events generated</span>
              <span className="summary-value">{payload?.latest_pipeline_run?.events_generated ?? 0}</span>
            </div>
            <div className="summary-item">
              <span className="summary-label">Source</span>
              <span className="summary-value">{payload?.latest_pipeline_run?.source ?? 'CCTV Processing'}</span>
            </div>
            <div className="summary-item">
              <span className="summary-label">Elapsed</span>
              <span className="summary-value">{formatDuration(payload?.latest_pipeline_run?.elapsed_seconds ?? null)}</span>
            </div>
          </div>

          <div className="summary-note admin-note">
            <strong>Artifacts</strong>
            <p>
              Debug video: {payload?.artifacts?.debug_video_path ?? 'artifacts/debug_video.mp4'}
              <br />
              JSONL events: {payload?.artifacts?.events_jsonl_path ?? 'data/events.jsonl'}
            </p>
          </div>
        </section>

        <section className="card admin-panel">
          <div className="panel-head">
            <div>
              <h2>Event stream</h2>
              <p className="card-subtitle">The most recent events in a clean, reviewable format.</p>
            </div>
          </div>

          <div className="admin-event-list">
            {(payload?.recent_events ?? []).map((event) => (
              <article key={`${event.visitor_id}-${event.timestamp}-${event.event_type}`} className="admin-event-row">
                <div>
                  <strong>{event.visitor_id}</strong>
                  <span>{event.event_type}</span>
                </div>
                <div>
                  <strong>{(event.confidence * 100).toFixed(0)}%</strong>
                  <span>{event.zone_id ?? 'Store floor'}</span>
                </div>
                <div>
                  <strong>{event.is_staff ? 'Staff' : 'Visitor'}</strong>
                  <span>{event.camera_id ?? 'camera'}</span>
                </div>
                <div>
                  <strong>{formatTimestamp(event.timestamp)}</strong>
                  <span>{typeof event.dwell_ms === 'number' ? `${Math.round(event.dwell_ms / 1000)}s dwell` : 'live event'}</span>
                </div>
              </article>
            ))}
            {!loading && (payload?.recent_events ?? []).length === 0 ? (
              <p className="muted">No events yet. Run the pipeline or seed demo data to populate the internal event stream.</p>
            ) : null}
          </div>
        </section>
      </section>
    </main>
  );
}
