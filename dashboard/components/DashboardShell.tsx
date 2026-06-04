'use client';

import { ReactNode } from 'react';
import { usePathname } from 'next/navigation';
import {
  ResponsiveContainer,
  PieChart,
  Pie,
  Cell,
  Tooltip,
  FunnelChart,
  Funnel,
  LabelList,
  Treemap,
} from 'recharts';
import { StatCard } from './StatCard';
import { HealthIndicator } from './HealthIndicator';
import { ProcessingOverlay } from './ProcessingOverlay';
import { useDashboardData } from '../hooks/useDashboardData';

type RouteKey = 'overview' | 'analytics' | 'heatmap' | 'funnel' | 'anomalies' | 'health';

const ROUTE_META: Record<
  RouteKey,
  {
    eyebrow: string;
    title: string;
    description: string;
    bullets: string[];
    summaryTitle: string;
    summaryBody: string;
  }
> = {
  overview: {
    eyebrow: 'Executive overview',
    title: 'Retail command center',
    description: 'A reviewer-friendly view of traffic, conversion, and floor health in one place.',
    bullets: ['KPI cards', 'Executive summary', 'Conversion overview', 'Business highlights'],
    summaryTitle: 'Executive snapshot',
    summaryBody: 'Use this view to explain the retail story first, then drill into the detailed route pages for proof.',
  },
  analytics: {
    eyebrow: 'Analytics',
    title: 'Visitor and engagement analytics',
    description: 'Focus on visitor volume, dwell behavior, and the trend story behind each store signal.',
    bullets: ['Visitor analytics', 'Dwell analytics', 'Engagement trends', 'Session confidence'],
    summaryTitle: 'Analytics lens',
    summaryBody: 'This page highlights how shoppers move, pause, and engage across the store layout.',
  },
  heatmap: {
    eyebrow: 'Heatmap',
    title: 'Zone performance and traffic concentration',
    description: 'See which parts of the floor attract the most attention and where engagement is strongest.',
    bullets: ['Zone rankings', 'Treemap view', 'Traffic concentration', 'Dwell depth'],
    summaryTitle: 'Heatmap lens',
    summaryBody: 'The strongest zones should stand out quickly, with long dwell areas and weak areas clearly separated.',
  },
  funnel: {
    eyebrow: 'Funnel',
    title: 'Conversion stages and drop-offs',
    description: 'Track the path from visits to purchases and identify the bottleneck stage that matters most.',
    bullets: ['Funnel visualization', 'Stage drop-offs', 'Conversion percentages', 'Bottleneck focus'],
    summaryTitle: 'Funnel lens',
    summaryBody: 'The funnel page tells the conversion story in a way that is simple to review and simple to defend.',
  },
  anomalies: {
    eyebrow: 'Anomalies',
    title: 'Detected exceptions and suggested action',
    description: 'Review severity, impact, and recommended follow-up steps for the active anomaly set.',
    bullets: ['Anomaly cards', 'Severity', 'Impact', 'Suggested action'],
    summaryTitle: 'Anomaly lens',
    summaryBody: 'Each card is written for reviewers: what happened, why it matters, and what to do next.',
  },
  health: {
    eyebrow: 'Health',
    title: 'API, database, and pipeline health',
    description: 'Check service status, event freshness, and pipeline processing health before you demo.',
    bullets: ['API health', 'Database health', 'Pipeline health', 'Event freshness'],
    summaryTitle: 'Health lens',
    summaryBody: 'This page answers the operational question quickly: is the system live, healthy, and fresh?',
  },
};

function resolveRoute(pathname: string | null): RouteKey {
  if (pathname?.startsWith('/analytics')) return 'analytics';
  if (pathname?.startsWith('/heatmap')) return 'heatmap';
  if (pathname?.startsWith('/funnel')) return 'funnel';
  if (pathname?.startsWith('/anomalies')) return 'anomalies';
  if (pathname?.startsWith('/health')) return 'health';
  return 'overview';
}

function safeNumber(value: unknown, fallback = 0) {
  return typeof value === 'number' && Number.isFinite(value) ? value : fallback;
}

function safeText(value: unknown, fallback = 'Not available') {
  if (typeof value !== 'string') return fallback;
  const trimmed = value.trim();
  return trimmed.length > 0 ? trimmed : fallback;
}

function formatPercent(value: number) {
  return `${safeNumber(value).toFixed(1)}%`;
}

function formatCompactNumber(value: number) {
  return new Intl.NumberFormat('en-IN', { notation: 'compact', maximumFractionDigits: 1 }).format(safeNumber(value));
}

function formatDurationMs(value: number | null | undefined) {
  const ms = safeNumber(value, 0);
  if (ms <= 0) return '0 sec';
  if (ms < 1000) return `${(ms / 1000).toFixed(1)} sec`;
  const totalSeconds = Math.round(ms / 1000);
  if (totalSeconds < 60) return `${totalSeconds} sec`;
  const minutes = Math.floor(totalSeconds / 60);
  const seconds = totalSeconds % 60;
  return seconds > 0 ? `${minutes} min ${seconds} sec` : `${minutes} min`;
}

function formatEta(seconds?: number | null) {
  if (seconds === null || seconds === undefined) return 'Calculating ETA';
  if (seconds <= 0) return 'Finalizing';
  if (seconds < 1) return `${seconds.toFixed(1)} sec remaining`;
  if (seconds < 60) return `Approximately ${Math.round(seconds)} sec remaining`;
  const minutes = Math.floor(seconds / 60);
  const remainder = Math.round(seconds % 60);
  return remainder > 0 ? `Approximately ${minutes} min ${remainder} sec remaining` : `Approximately ${minutes} min remaining`;
}

function formatTimestamp(value?: string | null) {
  if (!value) return 'Not available';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return 'Not available';
  return date.toLocaleString('en-IN', {
    dateStyle: 'medium',
    timeStyle: 'short',
  });
}

function formatAgo(seconds?: number | null) {
  if (seconds === null || seconds === undefined) return 'No recent event';
  if (seconds <= 0) return 'Just now';
  if (seconds < 60) return `${Math.round(seconds)} sec ago`;
  const minutes = Math.floor(seconds / 60);
  const remainder = seconds % 60;
  return remainder > 0 ? `${minutes} min ${remainder} sec ago` : `${minutes} min ago`;
}

function severityTone(severity: string) {
  if (severity === 'CRITICAL') return 'critical';
  if (severity === 'WARN') return 'warn';
  return 'good';
}

function impactLabel(severity: string) {
  if (severity === 'CRITICAL') return 'High operational impact';
  if (severity === 'WARN') return 'Medium operational impact';
  return 'Low operational impact';
}

function detectZone(text: string) {
  const zoneMatch = text.match(/zone\s+([a-z0-9_-]+)/i);
  if (zoneMatch?.[1]) return `Zone ${zoneMatch[1]}`;
  return 'Store-wide';
}

function EmptyChartState({
  title,
  description,
}: {
  title: string;
  description: string;
}) {
  return (
    <div className="chart-empty">
      <strong>{title}</strong>
      <p>{description}</p>
    </div>
  );
}

function ChartCard({
  title,
  subtitle,
  children,
}: {
  title: string;
  subtitle: string;
  children: ReactNode;
}) {
  return (
    <section className="card chart-card">
      <div className="panel-head">
        <div>
          <h2>{title}</h2>
          <p className="card-subtitle">{subtitle}</p>
        </div>
      </div>
      {children}
    </section>
  );
}

export function DashboardShell({
  children,
}: {
  children?: ReactNode;
}) {
  const pathname = usePathname();
  const route = resolveRoute(pathname);
  const routeMeta = ROUTE_META[route];

  const {
    storeId,
    data,
    error,
    derived,
    pipelineStatusTone,
    pipelineStatusLabel,
    runPipeline,
    seedDatabase,
    taskStatus,
    taskStage,
    taskMessage,
    taskProgress,
    taskEtaSeconds,
    isPipelineRunning,
    trends,
  } = useDashboardData();

  const latestPipelineRun = data.admin?.latest_pipeline_run ?? null;
  const recentEvents = data.admin?.recent_events ?? [];
  const topZones = derived.trafficDistribution.slice(0, 6);
  const dwellZones = derived.dwellDistribution.slice(0, 6);
  const heatZones = derived.heatZones.slice(0, 6);
  const funnelStages = derived.funnelStages;
  const anomalies = data.anomalies?.active_anomalies ?? [];
  const isTaskActive = taskStatus === 'pending' || taskStatus === 'running';
  const showTaskSummary = taskStatus !== null;
  const summaryTone = derived.summaryTone;
  const analyticsConfidence = safeText(derived.analyticsConfidence, 'UNKNOWN');

  const healthSnapshot = data.health;
  const apiHealthy = healthSnapshot?.service_status === 'OK';
  const dbHealthy = Boolean(healthSnapshot?.db_connected);
  const storeHealthy = derived.healthForStore?.status === 'OK' || derived.healthForStore?.status === 'operational';
  const pipelineHealthy = pipelineStatusTone !== 'critical';

  const routeContent = (() => {
    switch (route) {
      case 'analytics':
        return (
          <>
            <div className="middle-grid">
              <ChartCard title="Traffic concentration" subtitle="Which zones are drawing the most visitors?">
                <div className="chart-shell">
                  {topZones.length > 0 ? (
                    <ResponsiveContainer width="100%" height={320}>
                      <PieChart>
                        <Tooltip />
                        <Pie data={topZones} dataKey="value" nameKey="name" outerRadius={120}>
                          {topZones.map((entry, index) => (
                            <Cell key={`${entry.name}-${index}`} fill={entry.fill} />
                          ))}
                        </Pie>
                      </PieChart>
                    </ResponsiveContainer>
                  ) : (
                    <EmptyChartState title="No traffic data yet" description="Run the pipeline or seed demo data to populate visitor analytics." />
                  )}
                </div>
              </ChartCard>

              <ChartCard title="Dwell depth" subtitle="Which areas keep visitors engaged the longest?">
                <div className="chart-shell">
                  {dwellZones.length > 0 ? (
                    <ResponsiveContainer width="100%" height={320}>
                      <PieChart>
                        <Tooltip />
                        <Pie data={dwellZones} dataKey="dwellMs" nameKey="name" outerRadius={120}>
                          {dwellZones.map((entry, index) => (
                            <Cell key={`${entry.name}-${index}`} fill={entry.fill} />
                          ))}
                        </Pie>
                      </PieChart>
                    </ResponsiveContainer>
                  ) : (
                    <EmptyChartState title="No dwell data yet" description="The dwell chart will fill once the store has observed visitor sessions." />
                  )}
                </div>
              </ChartCard>
            </div>

            <div className="insight-grid">
              <section className="card analytics-summary">
                <div className="panel-head">
                  <div>
                    <h2>Trend summary</h2>
                    <p className="card-subtitle">The headline movements reviewers should notice first.</p>
                  </div>
                </div>
                <div className="summary-stack">
                  <div className="summary-item">
                    <span className="summary-label">Visitors</span>
                    <span className={`summary-value ${trends.visitorsTrend}`}>{trends.visitorsTrend.toUpperCase()}</span>
                  </div>
                  <div className="summary-item">
                    <span className="summary-label">Conversion</span>
                    <span className={`summary-value ${trends.conversionTrend}`}>{trends.conversionTrend.toUpperCase()}</span>
                  </div>
                  <div className="summary-item">
                    <span className="summary-label">Queue pressure</span>
                    <span className={`summary-value ${trends.queueTrend}`}>{trends.queueTrend.toUpperCase()}</span>
                  </div>
                  <div className="summary-item">
                    <span className="summary-label">Abandonment</span>
                    <span className={`summary-value ${trends.abandonmentTrend}`}>{trends.abandonmentTrend.toUpperCase()}</span>
                  </div>
                </div>
                <div className="summary-note">
                  <strong>Coverage</strong>
                  <p>
                    Analytics confidence is {analyticsConfidence}. {derived.coverageNote ?? 'The backend has enough signal to keep the review story coherent.'}
                  </p>
                </div>
              </section>

              <section className="card chart-card">
                <div className="panel-head">
                  <div>
                    <h2>Recent events</h2>
                    <p className="card-subtitle">A short event trace from the live stream.</p>
                  </div>
                </div>
                <div className="event-preview-list">
                  {derived.recentTimeline.map((event) => (
                    <div key={`${event.visitor_id}-${event.timestamp}-${event.event_type}`} className="event-preview-row">
                      <div>
                        <strong>{event.visitor_id}</strong>
                        <span>{event.event_type}</span>
                      </div>
                      <div>
                        <strong>{formatPercent(safeNumber(event.confidence) * 100)}</strong>
                        <span>{safeText(event.zone_id, 'Store floor')}</span>
                      </div>
                      <div>
                        <strong>{event.is_staff ? 'Staff' : 'Visitor'}</strong>
                        <span>{formatTimestamp(event.timestamp)}</span>
                      </div>
                    </div>
                  ))}
                  {derived.recentTimeline.length === 0 ? (
                    <EmptyChartState title="No recent events" description="Seed demo data or run the pipeline to populate the event timeline." />
                  ) : null}
                </div>
              </section>
            </div>
          </>
        );

      case 'heatmap':
        return (
          <>
            <div className="zones-layout">
              <ChartCard title="Treemap" subtitle="The floor map weighted by visitor concentration.">
                <div className="chart-shell treemap-shell">
                  {derived.treemapZones.length > 0 ? (
                    <ResponsiveContainer width="100%" height={320}>
                      <Treemap data={derived.treemapZones} dataKey="size" aspectRatio={4 / 3} stroke="#12121A" />
                    </ResponsiveContainer>
                  ) : (
                    <EmptyChartState title="No zone data yet" description="Treemap data appears after the store layout has been ingested." />
                  )}
                </div>
              </ChartCard>

              <section className="card chart-card">
                <div className="panel-head">
                  <div>
                    <h2>Zone rankings</h2>
                    <p className="card-subtitle">Ranked by visit frequency and overall score.</p>
                  </div>
                </div>
                <div className="zone-detail-grid">
                  {heatZones.map((zone) => {
                    const score = safeNumber(zone.overall_score);
                    const scoreTone = score >= 70 ? 'hot' : score >= 45 ? 'warm' : 'cold';
                    return (
                      <article key={zone.zone_id} className="zone-detail-card">
                        <div className="zone-detail-top">
                          <strong>{zone.zone_id}</strong>
                          <span className={`zone-temp ${scoreTone}`}>{Math.round(score)} score</span>
                        </div>
                        <div className="zone-meters">
                          <span>Visitors</span>
                          <strong>{formatCompactNumber(zone.visit_frequency)}</strong>
                        </div>
                        <div className="zone-meters">
                          <span>Avg dwell</span>
                          <strong>{formatDurationMs(zone.avg_dwell_ms)}</strong>
                        </div>
                        <div className="zone-progress">
                          <div className="zone-progress-bar" style={{ width: `${Math.min(100, Math.max(0, score))}%` }} />
                        </div>
                      </article>
                    );
                  })}
                  {heatZones.length === 0 ? (
                    <EmptyChartState title="No heatmap zones" description="Heatmap results will appear once the floor layout is available." />
                  ) : null}
                </div>
              </section>
            </div>

            <div className="middle-grid">
              <ChartCard title="Traffic concentration" subtitle="A compact view of where traffic is concentrated.">
                <div className="chart-shell">
                  {topZones.length > 0 ? (
                    <ResponsiveContainer width="100%" height={320}>
                      <PieChart>
                        <Tooltip />
                        <Pie data={topZones} dataKey="value" nameKey="name" outerRadius={120}>
                          {topZones.map((entry, index) => (
                            <Cell key={`${entry.name}-${index}`} fill={entry.fill} />
                          ))}
                        </Pie>
                      </PieChart>
                    </ResponsiveContainer>
                  ) : (
                    <EmptyChartState title="No traffic data yet" description="Traffic concentration will populate after the pipeline run." />
                  )}
                </div>
              </ChartCard>

              <section className="card analytics-summary">
                <div className="panel-head">
                  <div>
                    <h2>Heatmap summary</h2>
                    <p className="card-subtitle">Coverage and interpretation for the reviewer.</p>
                  </div>
                </div>
                <div className="summary-stack">
                  <div className="summary-item">
                    <span className="summary-label">Confidence</span>
                    <span className={`summary-value ${summaryTone}`}>{analyticsConfidence}</span>
                  </div>
                  <div className="summary-item">
                    <span className="summary-label">Top zone</span>
                    <span className="summary-value good">{derived.topZone?.zone_id ?? 'No zone data'}</span>
                  </div>
                  <div className="summary-item">
                    <span className="summary-label">Highest dwell</span>
                    <span className="summary-value warn">{derived.highestDwellZone?.zone_id ?? 'No dwell signal yet'}</span>
                  </div>
                </div>
                <div className="summary-note">
                  <strong>Coverage note</strong>
                  <p>{derived.coverageNote ?? 'The heatmap is using layout-aware zone data and will degrade gracefully if fields are missing.'}</p>
                </div>
              </section>
            </div>
          </>
        );

      case 'funnel':
        return (
          <>
            <div className="insight-grid">
              <ChartCard title="Funnel visualization" subtitle="The conversion sequence from entry to checkout.">
                <div className="chart-shell funnel-shell">
                  {funnelStages.length > 0 ? (
                    <ResponsiveContainer width="100%" height={340}>
                      <FunnelChart>
                        <Tooltip />
                        <Funnel data={funnelStages} dataKey="value" isAnimationActive>
                          <LabelList position="insideTop" fill="#fff" />
                        </Funnel>
                      </FunnelChart>
                    </ResponsiveContainer>
                  ) : (
                    <EmptyChartState title="No funnel data yet" description="Run the pipeline to populate conversion stages and drop-offs." />
                  )}
                </div>
              </ChartCard>

              <section className="card analytics-summary">
                <div className="panel-head">
                  <div>
                    <h2>Stage drop-offs</h2>
                    <p className="card-subtitle">Review the conversion percentage at each step.</p>
                  </div>
                </div>
                <div className="summary-stack">
                  {funnelStages.map((stage) => (
                    <div key={stage.stage} className="summary-item">
                      <span className="summary-label">{stage.label}</span>
                      <span className="summary-value good">
                        {formatPercent(stage.conversionPct)} conversion, {formatPercent(stage.drop_off_pct)} drop-off
                      </span>
                    </div>
                  ))}
                  {funnelStages.length === 0 ? (
                    <EmptyChartState title="No funnel stages" description="The funnel will render once the backend emits stage counts." />
                  ) : null}
                </div>
                <div className="summary-note">
                  <strong>Bottleneck</strong>
                  <p>{derived.weakestStage ? `${derived.weakestStage.label} is the weakest stage right now.` : 'No bottleneck can be identified yet.'}</p>
                </div>
              </section>
            </div>

            <div className="bottom-grid">
              <section className="card chart-card">
                <div className="panel-head">
                  <div>
                    <h2>Conversion percentages</h2>
                    <p className="card-subtitle">How much of the original audience makes it through.</p>
                  </div>
                </div>
                <div className="summary-stack">
                  {funnelStages.map((stage) => (
                    <div key={`${stage.stage}-conversion`} className="summary-item">
                      <span className="summary-label">{stage.label}</span>
                      <span className="summary-value">{formatCompactNumber(stage.value)} sessions</span>
                    </div>
                  ))}
                </div>
              </section>

              <section className="card chart-card">
                <div className="panel-head">
                  <div>
                    <h2>Business highlights</h2>
                    <p className="card-subtitle">A concise summary for the demo script.</p>
                  </div>
                </div>
                <div className="summary-note">
                  <strong>Storyline</strong>
                  <p>
                    The funnel is designed to show where shoppers hesitate, where they recover, and where the conversion path needs attention.
                  </p>
                </div>
              </section>

              <section className="card command-center">
                <div className="panel-head">
                  <div>
                    <h2>Pipeline context</h2>
                    <p className="card-subtitle">The latest run that powers the funnel view.</p>
                  </div>
                </div>
                <div className="command-grid">
                  <div className="command-stat">
                    <span>Status</span>
                    <strong>{latestPipelineRun?.status?.toUpperCase() ?? 'WAITING'}</strong>
                  </div>
                  <div className="command-stat">
                    <span>Events generated</span>
                    <strong>{formatCompactNumber(derived.eventsGenerated)}</strong>
                  </div>
                  <div className="command-stat">
                    <span>Source</span>
                    <strong>{latestPipelineRun?.source ?? 'CCTV Processing'}</strong>
                  </div>
                  <div className="command-stat">
                    <span>Confidence</span>
                    <strong>{analyticsConfidence}</strong>
                  </div>
                </div>
              </section>
            </div>
          </>
        );

      case 'anomalies':
        return (
          <>
            <div className="grid-anomalies">
              <section className="card anomaly-hero">
                <div className="panel-head">
                  <div>
                    <h2>Anomaly overview</h2>
                    <p className="card-subtitle">Active exceptions, severity, impact, and the next action to take.</p>
                  </div>
                </div>
                <div className="summary-stack">
                  <div className="summary-item">
                    <span className="summary-label">Active anomalies</span>
                    <span className="summary-value critical">{anomalies.length}</span>
                  </div>
                  <div className="summary-item">
                    <span className="summary-label">Checked at</span>
                    <span className="summary-value">{formatTimestamp(data.anomalies?.checked_at)}</span>
                  </div>
                  <div className="summary-item">
                    <span className="summary-label">Latest run</span>
                    <span className="summary-value">{latestPipelineRun?.status?.toUpperCase() ?? 'WAITING'}</span>
                  </div>
                </div>
                <div className="summary-note">
                  <strong>Operational note</strong>
                  <p>
                    Anomalies are written for reviewer clarity, with a plain-language description and an action that can be explained out loud.
                  </p>
                </div>
              </section>

              <section className="card">
                <div className="panel-head">
                  <div>
                    <h2>Active anomaly cards</h2>
                    <p className="card-subtitle">Each card includes impact, zone, and suggested action.</p>
                  </div>
                </div>
                <div className="anomaly-list">
                  {anomalies.map((anomaly) => {
                    const severityClass = severityTone(anomaly.severity);
                    const zone = detectZone(anomaly.description);
                    return (
                      <article key={anomaly.anomaly_id} className={`anomaly-item ${severityClass}`}>
                        <div className="anomaly-header">
                          <span className="anomaly-severity">{anomaly.severity}</span>
                          <h3 className="anomaly-type">{safeText(anomaly.anomaly_type, 'Unlabelled anomaly')}</h3>
                        </div>
                        <p className="anomaly-description">{safeText(anomaly.description, 'No description available.')}</p>
                        <div className="zone-meters">
                          <span>Affected zone</span>
                          <strong>{zone}</strong>
                        </div>
                        <div className="zone-meters">
                          <span>Detection time</span>
                          <strong>{formatTimestamp(data.anomalies?.checked_at)}</strong>
                        </div>
                        <div className="zone-meters">
                          <span>Impact</span>
                          <strong>{impactLabel(anomaly.severity)}</strong>
                        </div>
                        <p className="anomaly-action">Suggested action: {safeText(anomaly.suggested_action, 'Review the store state and confirm the issue is resolved.')}</p>
                      </article>
                    );
                  })}
                  {anomalies.length === 0 ? (
                    <EmptyChartState title="No active anomalies" description="The anomaly page will populate when the backend flags an exception." />
                  ) : null}
                </div>
              </section>
            </div>
          </>
        );

      case 'health':
        return (
          <>
            <div className="grid-health">
              <HealthIndicator
                label="API health"
                isHealthy={apiHealthy}
                lastEvent={`Checked ${formatTimestamp(healthSnapshot?.checked_at)}`}
              />
              <HealthIndicator
                label="Database health"
                isHealthy={dbHealthy}
                lastEvent={dbHealthy ? 'Database connectivity is healthy' : 'Database connection needs attention'}
              />
              <HealthIndicator
                label="Store health"
                isHealthy={storeHealthy}
                lastEvent={derived.secondsSinceLastEvent !== null ? `Event freshness: ${formatAgo(derived.secondsSinceLastEvent)}` : 'Event freshness not available'}
              />
              <HealthIndicator
                label="Pipeline health"
                isHealthy={pipelineHealthy}
                lastEvent={latestPipelineRun ? `Latest run: ${latestPipelineRun.status.toUpperCase()}` : 'No pipeline run yet'}
              />
              <HealthIndicator
                label="Processing health"
                isHealthy={isTaskActive || latestPipelineRun?.status === 'completed'}
                lastEvent={taskStatus ? `Current task: ${taskStatus}` : 'No run in progress'}
              />
              <section className="card analytics-summary">
                <div className="panel-head">
                  <div>
                    <h2>Health summary</h2>
                    <p className="card-subtitle">The essential operational checks for the reviewer.</p>
                  </div>
                </div>
                <div className="summary-stack">
                  <div className="summary-item">
                    <span className="summary-label">Service status</span>
                    <span className={`summary-value ${apiHealthy ? 'good' : 'critical'}`}>{healthSnapshot?.service_status ?? 'UNKNOWN'}</span>
                  </div>
                  <div className="summary-item">
                    <span className="summary-label">DB connected</span>
                    <span className={`summary-value ${dbHealthy ? 'good' : 'critical'}`}>{dbHealthy ? 'YES' : 'NO'}</span>
                  </div>
                  <div className="summary-item">
                    <span className="summary-label">Event freshness</span>
                    <span className="summary-value">{formatAgo(derived.secondsSinceLastEvent)}</span>
                  </div>
                </div>
                <div className="summary-note">
                  <strong>Latest pipeline</strong>
                  <p>{latestPipelineRun?.message ?? 'No pipeline run has completed yet.'}</p>
                </div>
              </section>
            </div>
          </>
        );

      default:
        return (
          <>
            <div className="middle-grid">
              <ChartCard title="Conversion overview" subtitle="The main funnel story at a glance.">
                <div className="chart-shell funnel-shell">
                  {funnelStages.length > 0 ? (
                    <ResponsiveContainer width="100%" height={340}>
                      <FunnelChart>
                        <Tooltip />
                        <Funnel data={funnelStages} dataKey="value" isAnimationActive>
                          <LabelList position="insideTop" fill="#fff" />
                        </Funnel>
                      </FunnelChart>
                    </ResponsiveContainer>
                  ) : (
                    <EmptyChartState title="No funnel data yet" description="Run the pipeline or seed demo data to populate conversion stages." />
                  )}
                </div>
              </ChartCard>

              <section className="card analytics-summary">
                <div className="panel-head">
                  <div>
                    <h2>Business highlights</h2>
                    <p className="card-subtitle">A concise executive summary of what matters most.</p>
                  </div>
                </div>
                <div className="summary-stack">
                  <div className="summary-item">
                    <span className="summary-label">Top zone</span>
                    <span className="summary-value good">{derived.topZone?.zone_id ?? 'No zone data'}</span>
                  </div>
                  <div className="summary-item">
                    <span className="summary-label">Highest dwell</span>
                    <span className="summary-value warn">{derived.highestDwellZone?.zone_id ?? 'No dwell signal yet'}</span>
                  </div>
                  <div className="summary-item">
                    <span className="summary-label">Bottleneck</span>
                    <span className="summary-value critical">{derived.weakestStage?.label ?? 'No bottleneck detected'}</span>
                  </div>
                  <div className="summary-item">
                    <span className="summary-label">Confidence</span>
                    <span className={`summary-value ${summaryTone}`}>{analyticsConfidence}</span>
                  </div>
                </div>
                <div className="summary-note">
                  <strong>Executive story</strong>
                  <p>
                    The dashboard shows {formatCompactNumber(derived.liveVisitorCount)} live visitors, {formatPercent((data.metrics?.conversion_rate ?? 0))} conversion,
                    and a clear operational view of queue and abandonment pressure.
                  </p>
                </div>
              </section>
            </div>

            <div className="bottom-grid">
              <ChartCard title="Top zones" subtitle="The most frequent floor areas right now.">
                <div className="chart-shell">
                  {topZones.length > 0 ? (
                    <ResponsiveContainer width="100%" height={300}>
                      <PieChart>
                        <Tooltip />
                        <Pie data={topZones} dataKey="value" nameKey="name" outerRadius={110}>
                          {topZones.map((entry, index) => (
                            <Cell key={`${entry.name}-${index}`} fill={entry.fill} />
                          ))}
                        </Pie>
                      </PieChart>
                    </ResponsiveContainer>
                  ) : (
                    <EmptyChartState title="No traffic distribution yet" description="Traffic concentration appears after the backend ingests events." />
                  )}
                </div>
              </ChartCard>

              <section className="card chart-card">
                <div className="panel-head">
                  <div>
                    <h2>Recent event trace</h2>
                    <p className="card-subtitle">A short human-readable trace from the latest batch.</p>
                  </div>
                </div>
                <div className="event-preview-list">
                  {derived.recentTimeline.map((event) => (
                    <div key={`${event.visitor_id}-${event.timestamp}-${event.event_type}`} className="event-preview-row">
                      <div>
                        <strong>{event.visitor_id}</strong>
                        <span>{safeText(event.event_type, 'event')}</span>
                      </div>
                      <div>
                        <strong>{safeText(event.zone_id, 'Store floor')}</strong>
                        <span>{formatPercent(safeNumber(event.confidence) * 100)}</span>
                      </div>
                      <div>
                        <strong>{event.is_staff ? 'Staff' : 'Visitor'}</strong>
                        <span>{formatTimestamp(event.timestamp)}</span>
                      </div>
                    </div>
                  ))}
                  {derived.recentTimeline.length === 0 ? (
                    <EmptyChartState title="No events yet" description="Seed demo data or run the pipeline to populate the event trace." />
                  ) : null}
                </div>
              </section>

              <section className="card command-center">
                <div className="panel-head">
                  <div>
                    <h2>Pipeline summary</h2>
                    <p className="card-subtitle">The data source that powers the overview.</p>
                  </div>
                </div>
                <div className="command-grid">
                  <div className="command-stat">
                    <span>Latest run</span>
                    <strong>{latestPipelineRun?.status?.toUpperCase() ?? 'WAITING'}</strong>
                  </div>
                  <div className="command-stat">
                    <span>Events generated</span>
                    <strong>{formatCompactNumber(derived.eventsGenerated)}</strong>
                  </div>
                  <div className="command-stat">
                    <span>Source</span>
                    <strong>{latestPipelineRun?.source ?? 'CCTV Processing'}</strong>
                  </div>
                  <div className="command-stat">
                    <span>Coverage</span>
                    <strong>{analyticsConfidence}</strong>
                  </div>
                </div>
              </section>
            </div>
          </>
        );
    }
  })();

  return (
    <div className="dashboard-shell">
      <div className="dashboard-backdrop" />
      <div className="dashboard-container">
        {children}

        <header className="header">
          <div className="brand-block">
            <div className="brand-mark">P</div>
            <div className="brand-copy">
              <p>Purplle Retail Intelligence</p>
              <span>Store pulse, conversion story, and floor health in one live cockpit</span>
            </div>
          </div>
          <div className="header-actions">
            <span className={`pipeline-badge ${pipelineStatusTone}`}>Pipeline {pipelineStatusLabel}</span>
            <span className="pipeline-badge muted">Events {formatCompactNumber(derived.eventsGenerated)}</span>
            <span className="pipeline-badge muted">Source {latestPipelineRun?.source ?? 'CCTV Processing'}</span>

            <div className="demo-actions">
              <button className="action-button demo-btn" onClick={() => runPipeline(true)} disabled={isPipelineRunning}>
                <span>Quick Demo</span>
                <span className="info-dot" aria-hidden="true">
                  i
                </span>
                <span className="info-tooltip" role="tooltip">
                  Runs CCTV clip analysis for a short pass (~30s) and refreshes analytics.
                  <div className="tooltip-sub">Uses pipeline.detect -&gt; ingest -&gt; metrics.</div>
                </span>
              </button>

              <button className="action-button secondary demo-btn" onClick={() => runPipeline(false)} disabled={isPipelineRunning}>
                <span>Full Demo</span>
                <span className="info-dot" aria-hidden="true">
                  i
                </span>
                <span className="info-tooltip" role="tooltip">
                  Runs full demo pipeline across traffic, dwell, queue, and conversion.
                  <div className="tooltip-sub">Uses pipeline.detect -&gt; ingest -&gt; metrics.</div>
                </span>
              </button>

              <button className="action-button ghost demo-btn" onClick={seedDatabase} disabled={isPipelineRunning}>
                <span>Seed Data</span>
              </button>
            </div>
          </div>
        </header>

        <main className="main-content">
          <ProcessingOverlay
            visible={isTaskActive}
            taskStatus={taskStatus}
            taskMessage={taskMessage}
            taskStage={taskStage}
            taskProgress={taskProgress}
            taskEtaSeconds={taskEtaSeconds}
          />

          {error ? (
            <div className="system-banner error">
              <div className="system-banner-copy">
                <strong>Dashboard data unavailable</strong>
                <p>{error}</p>
              </div>
            </div>
          ) : (
            <>
              <section className="card hero-panel">
                <div>
                  <p className="eyebrow">{routeMeta.eyebrow}</p>
                  <h1>{routeMeta.title}</h1>
                  <p className="hero-copy">{routeMeta.description}</p>
                  <div className="hero-pills">
                    {routeMeta.bullets.map((bullet) => (
                      <span key={bullet}>{bullet}</span>
                    ))}
                  </div>
                </div>

                <div className="hero-side">
                  <div className={`confidence-badge ${summaryTone}`}>
                    <span>{analyticsConfidence} confidence</span>
                    <small>{derived.coverageNote ?? 'The backend has enough signal to keep the story consistent.'}</small>
                  </div>
                  <div className="summary-note">
                    <strong>{routeMeta.summaryTitle}</strong>
                    <p>
                      {routeMeta.summaryBody} {latestPipelineRun ? `Latest run: ${latestPipelineRun.status.toUpperCase()} from ${latestPipelineRun.source ?? 'CCTV Processing'}.` : 'No pipeline run has been recorded yet.'}
                    </p>
                  </div>
                </div>
              </section>

              <div className="kpi-grid">
                <StatCard
                  label="Live Visitors"
                  value={formatCompactNumber(derived.liveVisitorCount)}
                  subtitle={`Trend: ${trends.visitorsTrend}`}
                  trend={{ label: `Trend: ${trends.visitorsTrend}`, direction: trends.visitorsTrend }}
                />
                <StatCard
                  label="Conversion"
                  value={formatPercent(data.metrics?.conversion_rate ?? 0)}
                  subtitle={`Trend: ${trends.conversionTrend}`}
                  trend={{ label: `Trend: ${trends.conversionTrend}`, direction: trends.conversionTrend }}
                />
                <StatCard
                  label="Queue Depth"
                  value={formatCompactNumber(data.metrics?.queue_depth ?? 0)}
                  subtitle={`Trend: ${trends.queueTrend}`}
                  trend={{ label: `Trend: ${trends.queueTrend}`, direction: trends.queueTrend }}
                />
                <StatCard
                  label="Abandonment"
                  value={formatPercent(data.metrics?.abandonment_rate ?? 0)}
                  subtitle={`Trend: ${trends.abandonmentTrend}`}
                  trend={{ label: `Trend: ${trends.abandonmentTrend}`, direction: trends.abandonmentTrend }}
                />
              </div>

              {routeContent}

              {showTaskSummary ? (
                <section className="system-banner">
                  <div className="system-banner-copy">
                    <strong>Pipeline run</strong>
                    <p>{taskMessage ?? 'The dashboard is updating the store story.'}</p>
                    <div className="progress-meta">
                      <span>Status: {taskStatus?.toUpperCase() ?? 'RUNNING'}</span>
                      {taskStage ? <span>Stage: {taskStage}</span> : null}
                      <span>{formatEta(taskEtaSeconds)}</span>
                    </div>
                  </div>
                  <div style={{ minWidth: 'min(460px, 100%)' }}>
                    {taskProgress !== null ? (
                      <div className="progress-track" aria-label="Pipeline progress">
                        <div className="progress-fill" style={{ width: `${Math.max(0, Math.min(100, taskProgress))}%` }} />
                      </div>
                    ) : null}
                  </div>
                </section>
              ) : null}

              <div className="footer-note">
                <span>Purplle Retail Intelligence dashboard</span>
                <span>
                  {latestPipelineRun?.elapsed_seconds !== undefined && latestPipelineRun?.elapsed_seconds !== null
                    ? `Run duration: ${formatDurationMs(latestPipelineRun.elapsed_seconds * 1000)}`
                    : 'Run duration: not available'}
                </span>
              </div>
            </>
          )}
        </main>
      </div>
    </div>
  );
}
