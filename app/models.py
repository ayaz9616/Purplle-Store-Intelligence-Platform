"""
API data models and validation schemas.

Defines request, response, and domain models used throughout
the Store Intelligence platform, ensuring consistent data
validation and API contracts across services.
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field, UUID4, field_validator


class EventType(str, Enum):
    ENTRY = "ENTRY"
    EXIT = "EXIT"
    ZONE_ENTER = "ZONE_ENTER"
    ZONE_EXIT = "ZONE_EXIT"
    ZONE_DWELL = "ZONE_DWELL"
    BILLING_QUEUE_JOIN = "BILLING_QUEUE_JOIN"
    BILLING_QUEUE_ABANDON = "BILLING_QUEUE_ABANDON"
    REENTRY = "REENTRY"


class EventMetadata(BaseModel):
    queue_depth: Optional[int] = None
    sku_zone: Optional[str] = None
    session_seq: int = 0

    # Confidence framework (never drop low-confidence events)
    low_confidence: Optional[bool] = None
    confidence_components: Optional[dict[str, Any]] = None


class StoreEvent(BaseModel):
    event_id: UUID4
    store_id: str = Field(min_length=1, max_length=50)
    camera_id: str = Field(min_length=1, max_length=50)
    visitor_id: str = Field(min_length=1, max_length=50)
    event_type: EventType
    timestamp: datetime
    zone_id: Optional[str] = Field(default=None, max_length=50)
    dwell_ms: int = Field(default=0, ge=0)
    is_staff: bool = False
    confidence: float = Field(ge=0.0, le=1.0)
    metadata: EventMetadata = Field(default_factory=EventMetadata)

    @field_validator("confidence")
    @classmethod
    def confidence_precision(cls, v: float) -> float:
        return round(float(v), 4)


class IngestRequest(BaseModel):
    events: list[StoreEvent] = Field(max_length=500)


class IngestResponse(BaseModel):
    accepted: int
    rejected: int
    duplicate: int
    errors: list[dict[str, Any]] = Field(default_factory=list)


class ZoneMetric(BaseModel):
    zone_id: str
    avg_dwell_ms: float
    unique_visitors: int
    engagement_score: float | None = None
    engagement_note: Optional[str] = None


class StoreMetrics(BaseModel):
    store_id: str
    date: str
    unique_visitors: int
    conversion_rate: float
    avg_dwell_ms: float
    queue_depth: int
    abandonment_rate: float
    zone_metrics: list[ZoneMetric]
    observed_zone_visits: int = 0
    estimated_zone_engagement: int = 0
    analytics_confidence: Literal["HIGH", "MEDIUM", "LOW"] = "LOW"
    coverage_note: Optional[str] = None
    data_window: str
    generated_at: datetime


class FunnelStage(BaseModel):
    stage: str
    count: int
    drop_off_pct: float


class FunnelResponse(BaseModel):
    store_id: str
    stages: list[FunnelStage]
    session_count: int
    window: str


class HeatmapZone(BaseModel):
    zone_id: str
    visit_frequency: int
    avg_dwell_ms: float
    conversion_visits: int
    estimated_engagement_visits: int = 0
    label_source: Literal["layout", "fallback", "observed"] = "layout"
    traffic_score: float = Field(ge=0.0, le=100.0)
    dwell_score: float = Field(ge=0.0, le=100.0)
    conversion_score: float = Field(ge=0.0, le=100.0)
    overall_score: float = Field(ge=0.0, le=100.0)


class HeatmapResponse(BaseModel):
    store_id: str
    zones: list[HeatmapZone]
    confidence_level: Literal["HIGH", "MEDIUM", "LOW"]
    confidence_reason: Optional[str] = None
    window: str


class InsightsResponse(BaseModel):
    store_id: str
    window: str
    top_zone: Optional[str]
    dead_zone: Optional[str]
    best_conversion_zone: Optional[str]
    queue_risk: Literal["LOW", "MEDIUM", "HIGH"]
    recommended_action: str
    business_summary: str
    confidence_level: Literal["HIGH", "LOW"]
    generated_at: datetime


class Anomaly(BaseModel):
    anomaly_id: str
    anomaly_type: Literal["QUEUE_SPIKE", "CONVERSION_DROP", "DEAD_ZONE", "STALE_FEED", "LOW_CONFIDENCE", "HOTSPOT_CONGESTION"]
    severity: Literal["INFO", "WARN", "CRITICAL"]
    description: str
    suggested_action: str
    detected_at: datetime
    metadata: dict[str, Any] = Field(default_factory=dict)


class AnomalyResponse(BaseModel):
    store_id: str
    active_anomalies: list[Anomaly]
    checked_at: datetime


class StoreHealth(BaseModel):
    store_id: str
    status: Literal["OK", "STALE_FEED", "NO_DATA"]
    last_event_ts: Optional[datetime]
    lag_minutes: Optional[float]


class HealthResponse(BaseModel):
    service_status: Literal["OK", "DEGRADED"]
    stores: list[StoreHealth]
    db_connected: bool
    checked_at: datetime


class JourneyEvent(BaseModel):
    event_type: EventType
    timestamp: datetime
    zone_id: Optional[str] = None
    dwell_ms: int = 0
    camera_id: str
    confidence: float = Field(ge=0.0, le=1.0)
    is_staff: bool = False
    metadata: dict[str, Any] = Field(default_factory=dict)


class JourneyResponse(BaseModel):
    visitor_id: str
    store_id: Optional[str] = None
    first_seen_at: Optional[datetime] = None
    last_seen_at: Optional[datetime] = None
    is_staff: bool = False
    zones_path: list[str] = Field(default_factory=list)
    timeline: list[JourneyEvent] = Field(default_factory=list)
