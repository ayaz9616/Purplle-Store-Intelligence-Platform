# Store Intelligence Platform

### Purplle Tech Challenge 2026 Submission

Transforming raw CCTV footage into real-time retail intelligence.

This project processes CCTV footage from retail stores, detects and tracks visitors, converts movement into structured behavioral events, correlates those events with store activity, and generates actionable business insights through a live analytics dashboard and REST API.

---

## 🎥 Demo Video

[![Store Intelligence Platform Demo](https://drive.google.com/thumbnail?id=1IO2TM66LYNLrfDUFxhKz2pPxtuU4KEUt)](https://drive.google.com/file/d/1K4QaHBc4g03dFVcSqQCRxJprLMMCtkru/view?usp=sharing)

**Click the thumbnail above to watch the complete end-to-end demonstration.**

The video demonstrates:

- End-to-end pipeline execution
- CCTV processing
- Event generation
- Real-time analytics
- Heatmap generation
- Funnel analysis
- Anomaly detection
- Dashboard interaction
- API verification

---

# Challenge Objective

Retail stores generate enormous amounts of customer activity data, but most of it remains unused.

While online platforms track every click, page view, and conversion, physical stores often lack visibility into:

- Visitor count
- Customer journeys
- Conversion rate
- Queue congestion
- Zone engagement
- Customer drop-off points
- Operational anomalies

The goal of this project is to transform raw CCTV footage into actionable business intelligence and provide retail teams with real-time visibility into store performance.

---

# What This System Does

Starting from raw CCTV footage, the platform:

1. Detects and tracks visitors
2. Generates structured retail events
3. Builds visitor sessions
4. Computes business KPIs
5. Detects operational anomalies
6. Serves analytics through APIs
7. Visualizes insights through a dashboard

---

# Architecture

```text
┌─────────────────────┐
│ CCTV Video Footage  │
└──────────┬──────────┘
           │
           ▼
┌─────────────────────┐
│ YOLO Detection      │
│ + Object Tracking   │
└──────────┬──────────┘
           │
           ▼
┌─────────────────────┐
│ Event Generation    │
│ ENTRY               │
│ EXIT                │
│ ZONE_ENTER          │
│ ZONE_EXIT           │
│ ZONE_DWELL          │
└──────────┬──────────┘
           │
           ▼
┌─────────────────────┐
│ PostgreSQL          │
│ Event Storage       │
└──────────┬──────────┘
           │
           ▼
┌─────────────────────┐
│ Analytics Engine    │
└──────────┬──────────┘
           │
           ▼
┌─────────────────────┐
│ FastAPI             │
│ Intelligence API    │
└──────────┬──────────┘
           │
           ▼
┌─────────────────────┐
│ Next.js Dashboard   │
└─────────────────────┘
```

---

# Features

## Detection Pipeline

- YOLO-based person detection
- Visitor tracking
- Entry and exit detection
- Session generation
- Re-entry handling
- Staff exclusion
- Confidence-aware detections
- Structured event generation

## Intelligence Layer

- Unique visitor analytics
- Conversion rate computation
- Zone-level dwell analysis
- Queue monitoring
- Customer journey funnel
- Operational anomaly detection

## Dashboard

- Real-time metrics
- Conversion funnel visualization
- Zone heatmaps
- Active anomaly monitoring
- Store performance overview

---

# Tech Stack

## Computer Vision

- YOLO
- OpenCV

## Backend

- FastAPI
- SQLAlchemy
- PostgreSQL

## Frontend

- Next.js
- TypeScript
- Tailwind CSS

## Infrastructure

- Docker
- Docker Compose

---

# Repository Structure

```text
store-intelligence/

├── app/
│   ├── api/
│   ├── analytics/
│   ├── ingestion/
│   ├── models/
│   ├── services/
│   └── main.py
│
├── dashboard/
│   ├── app/
│   ├── components/
│   ├── hooks/
│   └── lib/
│
├── pipeline/
│   ├── detection/
│   ├── tracking/
│   ├── events/
│   └── run_pipeline.py
│
├── data/
│
├── docs/
│   ├── DESIGN.md
│   ├── CHOICES.md
│   ├── ASSUMPTIONS.md
│   └── PLAN.md
│
├── tests/
│
├── docker-compose.yml
│
└── README.md
```

---

# Quick Start

## Prerequisites

Install:

- Docker
- Docker Compose

Verify installation:

```bash
docker --version
docker compose version
```

---

# Run Entire System

Clone repository:

```bash
git clone <repository-url>
cd store-intelligence
```

Start all services:

```bash
docker compose up --build
```

This command:

- Builds backend container
- Builds frontend container
- Starts PostgreSQL
- Applies migrations
- Starts FastAPI
- Starts Dashboard

No manual setup is required.

---

# Verify System Startup

After containers are healthy, open:

### Dashboard

http://localhost:3001

### Backend API

http://localhost:8000

### Swagger Documentation

http://localhost:8000/docs

### OpenAPI Schema

http://localhost:8000/openapi.json

---

# Running Demo Data

The platform includes deterministic demo scenarios for reviewers.

## Seed Demo Dataset

```bash
curl -X POST http://localhost:8000/admin/seed-demo
```

---

## Quick Demo Pipeline

```bash
curl -X POST http://localhost:8000/admin/run-pipeline/quick
```

---

## Full Demo Pipeline

```bash
curl -X POST http://localhost:8000/admin/run-pipeline/full
```

---

# Processing CCTV Footage

The supplied challenge dataset contains:

- Entry camera footage
- Main floor footage
- Billing area footage

Run pipeline processing:

```bash
docker compose exec backend python pipeline/run_pipeline.py
```

Generated events are automatically:

1. Validated
2. Stored
3. Ingested into analytics engine
4. Reflected in dashboard metrics

---

# API Endpoints

## Health

### Health Check

```http
GET /health
```

URL:

http://localhost:8000/health

Returns:

- Service status
- Feed freshness
- Last event timestamps

---

## Store Metrics

### Metrics Endpoint

```http
GET /stores/{store_id}/metrics
```

Example:

http://localhost:8000/stores/STORE_BLR_002/metrics

Returns:

- Unique visitors
- Conversion rate
- Queue depth
- Average dwell time
- Abandonment rate

---

## Funnel Analytics

### Funnel Endpoint

```http
GET /stores/{store_id}/funnel
```

Example:

http://localhost:8000/stores/STORE_BLR_002/funnel

Returns:

- Entry count
- Zone visitors
- Billing visitors
- Purchasers
- Stage drop-offs

---

## Heatmap Analytics

### Heatmap Endpoint

```http
GET /stores/{store_id}/heatmap
```

Example:

http://localhost:8000/stores/STORE_BLR_002/heatmap

Returns:

- Zone visit frequency
- Zone dwell statistics
- Confidence score
- Heatmap-ready data

---

## Anomaly Detection

### Anomalies Endpoint

```http
GET /stores/{store_id}/anomalies
```

Example:

http://localhost:8000/stores/STORE_BLR_002/anomalies

Returns:

- Queue spikes
- Conversion drops
- Dead zones
- Suggested actions
- Severity levels

---

## Event Ingestion

### Ingest Events

```http
POST /events/ingest
```

Example:

http://localhost:8000/events/ingest

Supports:

- Batch ingestion
- Deduplication
- Validation
- Partial success responses

---

## Debug Endpoint

### Debug

```http
GET /admin/debug
```

Example:

http://localhost:8000/admin/debug

Used for reviewer validation and troubleshooting.

---

# Dashboard Features

The dashboard visualizes:

- Total visitors
- Conversion rate
- Customer funnel
- Zone engagement
- Heatmaps
- Queue monitoring
- Anomaly alerts
- Live event activity

---

# Event Flow

The platform emits structured events such as:

```json
{
  "event_id": "uuid",
  "store_id": "STORE_BLR_002",
  "visitor_id": "VIS_123",
  "event_type": "ZONE_DWELL",
  "timestamp": "2026-03-03T14:22:10Z",
  "zone_id": "SKINCARE",
  "dwell_ms": 8400,
  "confidence": 0.91
}
```

Supported event types:

- ENTRY
- EXIT
- REENTRY
- ZONE_ENTER
- ZONE_EXIT
- ZONE_DWELL
- BILLING_QUEUE_JOIN
- BILLING_QUEUE_ABANDON

---

# Edge Cases Handled

The challenge dataset includes several real-world complexities.

This system addresses:

- Group entries
- Staff movement
- Re-entry visitors
- Partial occlusions
- Empty store periods
- Queue buildup
- Camera overlap
- Cross-zone movement

---

# Production Readiness

Implemented production-focused capabilities:

- Dockerized deployment
- Structured logging
- Health monitoring
- Event deduplication
- Idempotent ingestion
- Graceful error handling
- Automated tests
- Database persistence

---

# Documentation

Project documentation:

- `docs/DESIGN.md`
- `docs/CHOICES.md`
- `docs/ASSUMPTIONS.md`
- `docs/PLAN.md`

---

# Evaluation Alignment

This submission is designed around the official evaluation framework.

Focus areas include:

- Detection correctness
- Session-based analytics
- Funnel accuracy
- Production readiness
- Engineering decisions
- Real business insights

---

# Privacy Considerations

The system remains privacy-preserving.

- No facial recognition
- No identity storage
- No personal information collection
- Anonymous visitor tracking only

---

# Future Improvements

Potential extensions:

- Real-time RTSP streams
- Cross-camera re-identification
- Multi-store benchmarking
- Historical trend analytics
- Advanced forecasting
- Staff productivity analytics
- Cloud deployment support

---

# Author

**Mohammad Ayaz**

Purplle Tech Challenge 2026 Submission

Built to demonstrate end-to-end engineering, computer vision, analytics, and system design capabilities.
