'use client';

export function HealthIndicator({
  label,
  isHealthy,
  lastEvent,
}: {
  label: string;
  isHealthy: boolean;
  lastEvent?: string;
}) {
  return (
    <div className="health-indicator">
      <div className={`health-icon-shell ${isHealthy ? 'good' : 'critical'}`}>
        <span className={`status-dot ${isHealthy ? 'good' : 'critical'}`}></span>
      </div>
      <div className="health-copy">
        <span className="health-label">{label}</span>
        <span className={`health-state ${isHealthy ? 'good' : 'critical'}`}>{isHealthy ? 'Operational' : 'Needs attention'}</span>
      </div>
      {lastEvent && <span className="health-meta">{lastEvent}</span>}
    </div>
  );
}
