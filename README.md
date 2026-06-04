# Retail Store Intelligence Platform

Purplle Tech Challenge 2026 submission that converts CCTV activity into retail analytics, floor insights, and reviewer-friendly business storytelling.

## What It Solves

Retail teams do not need bounding boxes. They need answers:

- How many shoppers entered?
- Which zones held attention?
- Where did journeys stall before billing?
- Which areas are underperforming right now?
- Is the floor healthy enough to trust the analytics?

This project turns video-derived events into customer sessions, funnel metrics, heatmaps, anomalies, and an executive dashboard.

## Core Capabilities

- YOLO-based visitor detection and lightweight tracking
- Event-driven ingestion instead of raw frame storage
- Session-based funnel analytics
- Zone heatmaps with confidence-aware inferred engagement
- Reviewer-friendly anomaly detection with action suggestions
- Deterministic demo mode for repeatable recordings
- FastAPI backend, PostgreSQL storage, Next.js dashboard

## Architecture

```text
CCTV Clips
   |
   v
Detection + Tracking
   |
   v
Business Events
   |
   v
PostgreSQL
   |
   v
Session Builder + Analytics APIs
   |
   v
Dashboard + Demo Controls
```

## Quick Start

### Prerequisites

- Docker
- Docker Compose

### Run Everything

```bash
docker compose up --build
```

### Open the App

- Dashboard: `http://localhost:3001`
- API docs: `http://localhost:8000/docs`

### Demo Flows

Use one of these from the dashboard header:

- `Demo Mode`: loads a deterministic retail story with realistic zone traffic, dwell, queue pressure, and conversions
- `Quick Demo`: runs a shorter CCTV processing pass
- `Full Demo`: runs the full processing pass

You can also trigger them directly:

```bash
curl -X POST http://localhost:8000/admin/seed-demo
curl -X POST http://localhost:8000/admin/run-pipeline/quick
curl -X POST http://localhost:8000/admin/run-pipeline/full
```

## Useful APIs

- `GET /health`
- `GET /stores/{store_id}/metrics`
- `GET /stores/{store_id}/funnel`
- `GET /stores/{store_id}/heatmap`
- `GET /stores/{store_id}/anomalies`
- `GET /stores/{store_id}/insights`
- `GET /admin/debug`

## Project Structure

```text
app/          FastAPI routes, ingestion, analytics, admin helpers
dashboard/    Next.js reviewer dashboard
pipeline/     Detection, event generation, zone mapping
scripts/      Utility scripts
data/         Store layout, POS sample data, clips
docs/         Design rationale, assumptions, decisions
tests/        API and pipeline tests
```

## Documentation

- [Design](docs/DESIGN.md)
- [Engineering Choices](docs/CHOICES.md)
- [Assumptions](docs/ASSUMPTIONS.md)
- [Plan Notes](docs/PLAN.md)

## Notes for Reviewers

- Metrics are session-based, not raw event counts.
- Heatmaps distinguish observed activity from inferred engagement where coverage is sparse.
- Demo mode is deterministic and clearly labeled for recording quality.
- The platform avoids identity-based conversion attribution and stays privacy-preserving.

## Future Extensions

- Cross-camera re-identification
- Real-time stream processing
- Historical trend analytics
- Stronger POS attribution
- Store-to-store benchmarking

