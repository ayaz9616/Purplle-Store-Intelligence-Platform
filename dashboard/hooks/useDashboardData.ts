'use client';

import { useEffect, useMemo, useRef, useState } from 'react';
import type { DashboardData } from '../lib/types_reexport';

type TaskStatus = 'pending' | 'running' | 'completed' | 'failed';

type ConfidenceLevel = 'HIGH' | 'MEDIUM' | 'LOW';
type InsightTone = 'good' | 'warn' | 'critical';
type TrendDirection = 'up' | 'down' | 'flat';

const CHART_COLORS = ['#A855F7', '#22C55E', '#F59E0B', '#38BDF8', '#EF4444', '#8B5CF6', '#14B8A6', '#F97316'];

function asNumber(value: unknown) {
  return typeof value === 'number' && Number.isFinite(value) ? value : 0;
}

function asLabel(value: unknown, fallback = 'Unknown') {
  if (typeof value !== 'string') return fallback;
  const trimmed = value.trim();
  return trimmed.length > 0 ? trimmed : fallback;
}

function formatPercent(value: number) {
  return `${value.toFixed(1)}%`;
}

function formatCompactNumber(value: number) {
  return new Intl.NumberFormat('en-IN', { notation: 'compact', maximumFractionDigits: 1 }).format(value);
}

function formatMs(ms: number) {
  const roundedMs = Math.max(0, Math.round(ms));
  if (roundedMs === 0) {
    return '0 sec';
  }
  if (roundedMs < 1000) {
    return `${(roundedMs / 1000).toFixed(1)} sec`;
  }
  const totalSeconds = Math.round(roundedMs / 1000);
  if (totalSeconds >= 60) {
    const minutes = Math.floor(totalSeconds / 60);
    const seconds = totalSeconds % 60;
    return seconds > 0 ? `${minutes} min ${seconds} sec` : `${minutes} min`;
  }
  if (totalSeconds >= 1) {
    return `${totalSeconds} sec`;
  }
  return `${roundedMs} ms`;
}

function metricTrend(value: number, positiveThreshold: number, negativeThreshold: number, invert = false): TrendDirection {
  if (invert) {
    if (value <= positiveThreshold) return 'down';
    if (value >= negativeThreshold) return 'up';
    return 'flat';
  }
  if (value >= positiveThreshold) return 'up';
  if (value <= negativeThreshold) return 'down';
  return 'flat';
}

function metricTrendLabel(direction: TrendDirection, value: number, positiveThreshold: number, negativeThreshold: number, invert = false) {
  // Preserve existing UI behavior by returning same numeric trend string.
  return metricTrend(value, positiveThreshold, negativeThreshold, invert);
}

export type DerivedDashboard = ReturnType<typeof deriveDerived>;


function deriveDerived(args: {
  data: DashboardData;
  apiStoreId: string;
  recentEvents: Array<{
    confidence: number;
    visitor_id: string;
    event_type: string;
    timestamp: string;
    zone_id?: string | null;
    is_staff?: boolean;
  }>;
  latestPipelineRun: any;
}) {
  const { data, apiStoreId, recentEvents, latestPipelineRun } = args;

  const heatZones = [...(data.heatmap?.zones ?? [])]
    .map((zone) => ({
      ...zone,
      zone_id: asLabel(zone?.zone_id, 'Unmapped zone'),
      visit_frequency: asNumber(zone?.visit_frequency),
      avg_dwell_ms: asNumber(zone?.avg_dwell_ms),
      conversion_visits: asNumber(zone?.conversion_visits),
      estimated_engagement_visits: asNumber(zone?.estimated_engagement_visits),
      traffic_score: asNumber(zone?.traffic_score),
      dwell_score: asNumber(zone?.dwell_score),
      conversion_score: asNumber(zone?.conversion_score),
      overall_score: asNumber(zone?.overall_score),
    }))
    .sort((a, b) => b.visit_frequency - a.visit_frequency || b.overall_score - a.overall_score);

  const zoneMetrics = [...(data.metrics?.zone_metrics ?? [])]
    .map((zone) => ({
      ...zone,
      zone_id: asLabel(zone?.zone_id, 'Unmapped zone'),
      unique_visitors: asNumber(zone?.unique_visitors),
      avg_dwell_ms: asNumber(zone?.avg_dwell_ms),
      engagement_score: asNumber(zone?.engagement_score),
      engagement_note: typeof zone?.engagement_note === 'string' ? zone.engagement_note : '',
    }))
    .sort((a, b) => b.unique_visitors - a.unique_visitors || b.avg_dwell_ms - a.avg_dwell_ms);

  const funnelStages = (data.funnel?.stages ?? []).map((stage: any, index: number, arr: any[]) => {
    const stageCount = asNumber(stage?.count);
    const stageKey = asLabel(stage?.stage);
    const baseCount = asNumber(arr[0]?.count);
    return {
      ...stage,
      stage: stageKey,
      count: stageCount,
      drop_off_pct: asNumber(stage?.drop_off_pct),
      label: stageKey.replace(/_/g, ' '),
      value: stageCount,
      fill: CHART_COLORS[index % CHART_COLORS.length],
      conversionPct: index === 0 || baseCount === 0 ? 100 : Number(((stageCount / baseCount) * 100).toFixed(1)),
    };
  });

  const recentConfidenceAverage = recentEvents.length
    ? recentEvents.reduce((sum, event) => sum + (event.confidence ?? 0), 0) / recentEvents.length
    : 0;

  const confidenceLevel: ConfidenceLevel =
    recentConfidenceAverage >= 0.82 ? 'HIGH' : recentConfidenceAverage >= 0.62 ? 'MEDIUM' : 'LOW';

  const liveVisitorMetric = asNumber(data.metrics?.unique_visitors);
  const liveVisitorCount = liveVisitorMetric > 0 ? liveVisitorMetric : new Set(recentEvents.map((event) => (event as any).visitor_id)).size;
  const eventsGenerated = asNumber(latestPipelineRun?.events_generated) || recentEvents.length;
  const eventsPerSecond = typeof latestPipelineRun?.events_per_second === 'number' ? latestPipelineRun.events_per_second : null;

  const topZone = heatZones[0] ?? null;
  const highestDwellZone = [...heatZones].sort((a, b) => b.avg_dwell_ms - a.avg_dwell_ms)[0] ?? null;
  const weakestStage =
    funnelStages.length > 1 ? [...funnelStages.slice(1)].sort((a, b) => b.drop_off_pct - a.drop_off_pct)[0] ?? null : null;

  const trafficDistribution = heatZones
    .filter((zone) => zone.visit_frequency > 0)
    .map((zone, index) => ({
      zone_id: zone.zone_id,
      name: zone.zone_id ?? 'Unmapped zone',
      value: asNumber(zone.visit_frequency),
      fill: CHART_COLORS[index % CHART_COLORS.length],
    }));

  const dwellDistribution = heatZones
    .filter((zone) => zone.avg_dwell_ms > 0)
    .map((zone, index) => ({
      zone_id: zone.zone_id,
      name: zone.zone_id ?? 'Unmapped zone',
      dwellMs: asNumber(zone.avg_dwell_ms),
      dwellLabel: formatMs(asNumber(zone.avg_dwell_ms)),
      fill: CHART_COLORS[index % CHART_COLORS.length],
    }));

  const treemapZones = heatZones.map((zone) => ({
    zone_id: zone.zone_id,
    name: zone.zone_id ?? 'Unmapped zone',
    size: Math.max(asNumber(zone.visit_frequency), 1),
    score: asNumber(zone.overall_score),
    visitors: asNumber(zone.visit_frequency),
    dwell: asNumber(zone.avg_dwell_ms),
    fill: zone.overall_score >= 70 ? '#22C55E' : zone.overall_score >= 45 ? '#F59E0B' : '#EF4444',
  }));

  const recentTimeline = recentEvents.slice(0, 6);

  const summaryTone: InsightTone = confidenceLevel === 'HIGH' ? 'good' : confidenceLevel === 'MEDIUM' ? 'warn' : 'critical';

  const healthForStore = data.health?.stores?.find((store: any) => store.store_id === apiStoreId);

  const lastEventDate = healthForStore?.last_event_ts ? new Date(healthForStore.last_event_ts) : null;
  const secondsSinceLastEvent = lastEventDate ? Math.round((Date.now() - lastEventDate.getTime()) / 1000) : null;

  const entryEvents = recentEvents.filter((event: any) => event.event_type === 'ENTRY' || event.event_type === 'REENTRY').length;
  const exitEvents = recentEvents.filter((event: any) => event.event_type === 'EXIT' || event.event_type === 'BILLING_QUEUE_ABANDON').length;

  return {
    heatZones,
    zoneMetrics,
    funnelStages,
    confidenceLevel,
    recentConfidenceAverage,
    liveVisitorCount,
    eventsGenerated,
    eventsPerSecond,
    topZone,
    highestDwellZone,
    weakestStage,
    trafficDistribution,
    dwellDistribution,
    treemapZones,
    recentTimeline,
    summaryTone,
    healthForStore,
    secondsSinceLastEvent,
    entryEvents,
    exitEvents,
    analyticsConfidence: (data.metrics as any)?.analytics_confidence ?? (data.heatmap as any)?.confidence_level ?? confidenceLevel,
    coverageNote: (data.metrics as any)?.coverage_note ?? (data.heatmap as any)?.confidence_reason ?? null,

    formatPercent,
    formatCompactNumber,
    formatMs,
    metricTrend: (v: number, pos: number, neg: number, invert?: boolean) => metricTrend(v, pos, neg, invert),
  };
}

export function useDashboardData() {
  const apiBase = useMemo(() => process.env.NEXT_PUBLIC_API_URL ?? 'http://localhost:8000', []);
  const [storeId] = useState('ST1008');

  const [data, setData] = useState<DashboardData>({
    health: null,
    metrics: null,
    funnel: null,
    heatmap: null,
    anomalies: null,
    admin: null,
  });

  const [error, setError] = useState<string | null>(null);

  const [taskId, setTaskId] = useState<string | null>(null);
  const [taskStatus, setTaskStatus] = useState<TaskStatus | null>(null);
  const [taskMessage, setTaskMessage] = useState<string | null>(null);
  const [taskStage, setTaskStage] = useState<string | null>(null);
  const [taskProgress, setTaskProgress] = useState<number | null>(null);
  const [taskEtaSeconds, setTaskEtaSeconds] = useState<number | null>(null);

  const pollingInterval = useRef<number | null>(null);
  const refreshTimeout = useRef<number | null>(null);

  function clearRefreshTimeout() {
    if (refreshTimeout.current) {
      window.clearTimeout(refreshTimeout.current);
      refreshTimeout.current = null;
    }
  }

  function clearTaskState() {
    setTaskId(null);
    setTaskStatus(null);
    setTaskMessage(null);
    setTaskStage(null);
    setTaskProgress(null);
    setTaskEtaSeconds(null);
  }

  const recentEvents = data.admin?.recent_events ?? [];
  const latestPipelineRun = data.admin?.latest_pipeline_run ?? null;

  const pipelineStatusTone =
    latestPipelineRun?.status === 'completed' ? 'good' : latestPipelineRun?.status === 'failed' ? 'critical' : 'warn';

  const pipelineStatusLabel = latestPipelineRun ? latestPipelineRun.status.toUpperCase() : 'WAITING';

  const loadData = async (isInitialLoad = false) => {
    if (isInitialLoad) setError(null);
    try {
      const fetchJson = async <T,>(url: string): Promise<T | null> => {
        const response = await fetch(url);
        if (!response.ok) {
          throw new Error(`${response.status} ${response.statusText}`);
        }
        return (await response.json()) as T;
      };

      const [health, metrics, funnel, heatmap, anomalies, admin] = await Promise.allSettled([
        fetchJson(`${apiBase}/health`),
        fetchJson(`${apiBase}/stores/${storeId}/metrics`),
        fetchJson(`${apiBase}/stores/${storeId}/funnel`),
        fetchJson(`${apiBase}/stores/${storeId}/heatmap`),
        fetchJson(`${apiBase}/stores/${storeId}/anomalies`),
        fetchJson(`${apiBase}/admin/debug?store_id=${storeId}`),
      ]);

      const nextData: DashboardData = {
        health: health.status === 'fulfilled' ? (health.value as DashboardData['health']) : null,
        metrics: metrics.status === 'fulfilled' ? (metrics.value as DashboardData['metrics']) : null,
        funnel: funnel.status === 'fulfilled' ? (funnel.value as DashboardData['funnel']) : null,
        heatmap: heatmap.status === 'fulfilled' ? (heatmap.value as DashboardData['heatmap']) : null,
        anomalies: anomalies.status === 'fulfilled' ? (anomalies.value as DashboardData['anomalies']) : null,
        admin: admin.status === 'fulfilled' ? (admin.value as DashboardData['admin']) : null,
      };

      setData((previous) => ({
        health: nextData.health ?? previous.health,
        metrics: nextData.metrics ?? previous.metrics,
        funnel: nextData.funnel ?? previous.funnel,
        heatmap: nextData.heatmap ?? previous.heatmap,
        anomalies: nextData.anomalies ?? previous.anomalies,
        admin: nextData.admin ?? previous.admin,
      }));

      const allFailed = [health, metrics, funnel, heatmap, anomalies, admin].every((result) => result.status === 'rejected');
      if (isInitialLoad && allFailed) {
        setError('Unable to load dashboard data right now.');
      }
    } catch (e: any) {
      if (isInitialLoad) setError(e?.message ?? 'Failed to load dashboard');
    }
  };

  useEffect(() => {
    let cancelled = false;
    const initialLoad = async () => {
      if (!cancelled) await loadData(true);
    };
    initialLoad();
    const timer = window.setInterval(() => loadData(false), 5000);
    return () => {
      cancelled = true;
      clearRefreshTimeout();
      window.clearInterval(timer);
    };
  }, [apiBase, storeId]);

  const isPipelineRunning = taskStatus === 'pending' || taskStatus === 'running';

  useEffect(() => {
    const pollStatus = async () => {
      if (!taskId) return;
      try {
        const response = await fetch(`${apiBase}/admin/task-status/${taskId}`);
        if (!response.ok) {
          setTaskStatus('failed');
          setTaskMessage(`Error fetching status: ${response.statusText}`);
          if (pollingInterval.current) clearInterval(pollingInterval.current);
          return;
        }
        const statusData = await response.json();
        setTaskStatus(statusData.status);
        setTaskMessage(statusData.message);
        setTaskStage(statusData.stage ?? null);
        setTaskProgress(typeof statusData.progress_pct === 'number' ? statusData.progress_pct : null);
        setTaskEtaSeconds(typeof statusData.eta_seconds === 'number' ? statusData.eta_seconds : null);

        if (statusData.status === 'completed' || statusData.status === 'failed') {
          if (pollingInterval.current) clearInterval(pollingInterval.current);
          clearRefreshTimeout();
          refreshTimeout.current = window.setTimeout(() => {
            if (statusData.status === 'completed') {
              loadData(true);
            }
            clearTaskState();
          }, statusData.status === 'completed' ? 2200 : 3000);
        }
      } catch (e: any) {
        setTaskStatus('failed');
        setTaskMessage(`Polling failed: ${e.message}`);
        if (pollingInterval.current) clearInterval(pollingInterval.current);
        clearRefreshTimeout();
        refreshTimeout.current = window.setTimeout(() => {
          clearTaskState();
        }, 3000);
      }
    };

    if (taskId && isPipelineRunning) {
      pollingInterval.current = window.setInterval(pollStatus, 2000);
    }

    return () => {
      if (pollingInterval.current) clearInterval(pollingInterval.current);
      clearRefreshTimeout();
    };
  }, [taskId, isPipelineRunning, apiBase]);

  async function runPipeline(quick: boolean) {
    const mode = quick ? 'quick' : 'full';
    setTaskStatus('pending');
    setTaskMessage(`Initializing ${mode} demo run...`);
    setTaskStage('Preparing inputs');
    setTaskProgress(2);
    setTaskEtaSeconds(quick ? 45 : 120);
    setTaskId(null);

    try {
      const response = await fetch(`${apiBase}/admin/run-pipeline/${mode}`, { method: 'POST' });
      if (!response.ok) {
        throw new Error(`HTTP ${response.status} from API`);
      }
      const payload = await response.json();
      setTaskId(payload.task_id);
      setTaskMessage(payload.message || 'Pipeline run initiated. Polling for status...');
    } catch (e: any) {
      setTaskStatus('failed');
      setTaskMessage(`Failed to start ${mode} pipeline run: ${e?.message ?? 'Unknown error'}`);
      clearRefreshTimeout();
      refreshTimeout.current = window.setTimeout(() => {
        clearTaskState();
      }, 3000);
    }
  }

  async function seedDatabase() {
    setTaskStatus('running');
    setTaskMessage('Loading deterministic demo story...');
    setTaskStage('Seeding demo mode');
    setTaskProgress(25);
    setTaskEtaSeconds(8);
    try {
      const response = await fetch(`${apiBase}/admin/seed-demo`, { method: 'POST' });
      if (!response.ok) {
        throw new Error(`HTTP ${response.status} from API`);
      }
      await response.json();
      setTaskStatus('completed');
      setTaskStage('Demo mode ready');
      setTaskProgress(100);
      setTaskEtaSeconds(0);
      setTaskMessage('Demo mode loaded with a deterministic retail story across traffic, dwell, queue, and conversion.');
      clearRefreshTimeout();
      refreshTimeout.current = window.setTimeout(() => {
        loadData(true);
        clearTaskState();
      }, 2000);
    } catch (e: any) {
      setTaskStatus('failed');
      setTaskMessage(`Failed to seed database: ${e?.message ?? 'Unknown error'}`);
      clearRefreshTimeout();
      refreshTimeout.current = window.setTimeout(() => {
        clearTaskState();
      }, 3000);
    }
  }

  const derived = useMemo(() => {
    return deriveDerived({ data, apiStoreId: storeId, recentEvents: recentEvents as any, latestPipelineRun });
  }, [data, storeId, recentEvents, latestPipelineRun]);

  const visitorsTrend = metricTrend(derived.liveVisitorCount, 20, 5);
  const conversionTrend = metricTrend((data.metrics as any)?.conversion_rate ?? 0, 8, 2);
  const queueTrend = metricTrend((data.metrics as any)?.queue_depth ?? 0, 5, 2, true);
  const abandonmentTrend = metricTrend((data.metrics as any)?.abandonment_rate ?? 0, 20, 8, true);

  return {
    apiBase,
    storeId,
    data,
    error,
    derived,
    recentEvents,
    latestPipelineRun,
    pipelineStatusTone,
    pipelineStatusLabel,

    taskId,
    taskStatus,
    taskMessage,
    taskStage,
    taskProgress,
    taskEtaSeconds,
    isPipelineRunning,

    runPipeline,
    seedDatabase,

    trends: {
      visitorsTrend,
      conversionTrend,
      queueTrend,
      abandonmentTrend,
    },

    refresh: () => loadData(true),
  };
}

