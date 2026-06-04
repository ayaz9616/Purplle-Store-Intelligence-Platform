export const Tab = {
  Overview: 'Overview',
  Zones: 'Zones',
  Anomalies: 'Anomalies',
  Health: 'Health',
} as const;

export type TabValue = (typeof Tab)[keyof typeof Tab];

export type StoreMetrics = {
  store_id: string;
  date: string;
  unique_visitors: number;
  conversion_rate: number;
  avg_dwell_ms: number;
  queue_depth: number;
  abandonment_rate: number;
  zone_metrics: Array<{
    zone_id: string;
    avg_dwell_ms: number;
    unique_visitors: number;
    engagement_score?: number | null;
    engagement_note?: string | null;
  }>;
  observed_zone_visits?: number;
  estimated_zone_engagement?: number;
  analytics_confidence?: 'HIGH' | 'MEDIUM' | 'LOW';
  coverage_note?: string | null;
  data_window: string;
  generated_at: string;
};

export type Funnel = {
  store_id: string;
  stages: Array<{ stage: string; count: number; drop_off_pct: number }>;
  session_count: number;
  window: string;
};

export type Heatmap = {
  store_id: string;
  zones: Array<{
    zone_id: string;
    visit_frequency: number;
    avg_dwell_ms: number;
    conversion_visits: number;
    estimated_engagement_visits?: number;
    label_source?: 'layout' | 'fallback' | 'observed';
    traffic_score: number;
    dwell_score: number;
    conversion_score: number;
    overall_score: number;
  }>;
  confidence_level: 'HIGH' | 'MEDIUM' | 'LOW';
  confidence_reason?: string | null;
  window: string;
};

export type AnomalyResponse = {
  store_id: string;
  active_anomalies: Array<{
    anomaly_id: string;
    anomaly_type: string;
    severity: 'INFO' | 'WARN' | 'CRITICAL';
    description: string;
    suggested_action: string;
  }>;
  checked_at: string;
};

export type HealthResponse = {
  service_status: 'OK' | 'DEGRADED';
  stores: Array<{ store_id: string; status: string; lag_minutes?: number | null; last_event_ts?: string }>;
  db_connected: boolean;
  checked_at: string;
};

export type AdminDebug = {
  recent_events: Array<{
    visitor_id: string;
    event_type: string;
    zone_id?: string | null;
    confidence: number;
    timestamp: string;
    store_id?: string;
    camera_id?: string;
    is_staff?: boolean;
    dwell_ms?: number;
  }>;
  low_confidence_count: number;
  latest_pipeline_run?: {
    task_id: string;
    status: 'pending' | 'running' | 'completed' | 'failed';
    message: string;
    stage?: string | null;
    progress_pct?: number | null;
    eta_seconds?: number | null;
    events_generated?: number | null;
    source?: string | null;
    output_artifact?: string | null;
    elapsed_seconds?: number | null;
    events_per_second?: number | null;
  } | null;
  artifacts?: {
    debug_video_path?: string;
    events_jsonl_path?: string;
  };
};

export type DashboardData = {
  health: HealthResponse | null;
  metrics: StoreMetrics | null;
  funnel: Funnel | null;
  heatmap: Heatmap | null;
  anomalies: AnomalyResponse | null;
  admin: AdminDebug | null;
};
