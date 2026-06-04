# Retail Store Intelligence Platform - Design

[Back to README](../README.md)

## Overview

This project converts CCTV footage from a Purplle retail store into the business metric that matters most for the challenge:

```text
Offline Store Conversion Rate = Visitors Who Purchased / Unique Visitors
```

The system is not designed around showing bounding boxes. It is designed around answering store questions:

- How many real customer sessions entered the store?
- Which sessions reached product zones and billing?
- Which sessions can reasonably be matched to POS transactions?
- Where did customers spend time before converting or dropping off?
- How much confidence should the reviewer place in those answers?

That framing affected almost every implementation choice. Raw detections are useful only as input. The application stores business events, builds visitor sessions, correlates sessions with POS records, and exposes conversion, funnel, heatmap, anomaly, journey, and health views.

## Problem Framing

CCTV analytics for offline conversion is more than detecting people in frames.

A detector can say "there is a person here." The business question is different: "was this a customer visit, did that visit reach billing, and did it turn into a purchase?" Answering that requires event interpretation, session boundaries, staff exclusion, re-entry handling, and careful treatment of partial camera coverage.

The repository reflects that split:

- `pipeline/` turns clips into structured observations.
- `app/ingestion.py` validates and stores those observations, then updates session state.
- `pipeline/pos_correlator.py` links eligible sessions to POS transactions by store and time.
- `app/metrics.py`, `app/funnel.py`, `app/heatmap.py`, `app/anomalies.py`, and `app/insights.py` compute business views.
- `dashboard/` presents the conversion story and lets a reviewer run the demo path.

The main design decision was to treat CCTV as a source of retail events, not as the database itself.

## Design Goals

1. Measure conversion from sessions, not raw detections.

   A person may generate many frame detections and many zone events. Counting those directly would inflate visitors and distort conversion rate. The system builds `visitor_sessions` and uses those sessions as the analytics unit.

2. Keep metrics explainable.

   Every KPI shown in the dashboard can be traced back to events and sessions. The journey endpoint exists for this reason: a reviewer can inspect a visitor's ordered timeline instead of trusting a black-box metric.

3. Handle imperfect retail video.

   The code accepts that cameras may miss people, detections may be low-confidence, and billing may not be perfectly visible. It keeps confidence values, exposes coverage notes, and degrades to lower confidence instead of silently pretending the data is complete.

4. Prefer a working end-to-end system over model complexity.

   The challenge rewards functional correctness and engineering judgment. The system uses YOLOv8 and ByteTrack when available, but avoids deep re-identification, face recognition, and raw-frame storage because those would add complexity without directly improving the challenge metric enough.

5. Make the reviewer path reproducible.

   Docker Compose starts PostgreSQL, the API, and the dashboard. Admin endpoints can seed deterministic demo data or run the CCTV pipeline. This makes the submission easier to evaluate and easier to debug.

## System Architecture

```text
Recorded CCTV clips
        |
        v
pipeline.detect
YOLOv8 person detection + ByteTrack tracking
        |
        v
ZoneMapper + StaffDetector + AppearanceReentryMatcher
        |
        v
JSONL business events
ENTRY, REENTRY, ZONE_ENTER, ZONE_DWELL, BILLING_QUEUE_JOIN, EXIT
        |
        v
scripts/ingest_events.py / POST /events/ingest
Pydantic validation, duplicate checks, session projection
        |
        v
PostgreSQL
events, visitor_sessions, pos_transactions
        |
        v
Analytics APIs
metrics, funnel, heatmap, anomalies, insights, journeys, health
        |
        v
Next.js dashboard
reviewer controls, KPI cards, funnel, heatmap, anomaly and health views
```

### Component Responsibilities

`pipeline.detect` processes clips offline. It detects people, tracks them, maps their floor position to store zones, emits movement and dwell events, marks billing queue interactions, and closes open sessions at the end of a clip.

`pipeline.emit` defines the event schema and writes JSONL. I kept this small on purpose. A queue or broker would be more appropriate for live multi-store streaming, but JSONL is simpler to inspect and works well for challenge evaluation.

`app.ingestion` is the boundary between generated observations and stored analytics state. It validates event payloads with Pydantic, rejects duplicate event IDs, checks near-duplicate cross-camera events, inserts rows into PostgreSQL, updates `visitor_sessions`, and applies POS attribution.

`PostgreSQL` stores three main facts: raw business events, session projections, and POS transactions. I chose PostgreSQL over SQLite because the API serves reads while ingestion writes, and JSONB metadata/indexes are useful for event analytics.

`Analytics APIs` are intentionally query-oriented. Metrics and funnels are computed from the database rather than baked into the detector. That makes the business rules easier to test and change without rerunning the computer vision layer.

`dashboard` is a reviewer-facing product surface. It is not only a chart page; it exposes demo controls, processing status, health, recent event traces, and confidence notes so the reviewer can see how the story was produced.

## Detection Pipeline

The pipeline uses YOLOv8 (`yolov8s.pt`) for person detection and Ultralytics tracking with ByteTrack where available. It processes every tenth frame (`PROCESS_EVERY_N = 10`) to reduce compute while preserving enough movement signal for store-level analytics.

The detector emits these event types:

- `ENTRY`
- `REENTRY`
- `ZONE_ENTER`
- `ZONE_EXIT`
- `ZONE_DWELL`
- `BILLING_QUEUE_JOIN`
- `BILLING_QUEUE_ABANDON`
- `EXIT`

The important decision here was not "which model is best." The challenge metric depends more on consistent sessions than on squeezing out marginal detector accuracy. YOLOv8 was selected because it is practical to run in Docker, works well enough for person detection, and has an existing tracking path. Heavier models or multi-stage trackers might improve difficult frames, but they would also make the system harder to run, debug, and explain.

The pipeline includes a synthetic fallback when ML dependencies are unavailable or no events are emitted. That fallback is not presented as real CV accuracy. It exists so the API and dashboard can still be evaluated end to end in constrained environments. The accepted tradeoff is that fallback data is only for system demonstration, while actual clip processing remains the primary path.

## Zone Mapping

`pipeline.zone_mapper.ZoneMapper` maps each detected person to a logical store zone from `data/store_layout.json`. It uses the bottom-center point of the bounding box as an estimate of the person's floor contact point, then performs a polygon hit test.

This is a practical retail choice. Store managers do not need centimeter-accurate coordinates; they need to know whether a shopper engaged with `MAKEUP`, `HAIRCARE`, `SKINCARE`, `FRAGRANCE`, `TRYON_1`, `TRYON_2`, `FOH_WAIT`, or `CASH_COUNTER`.

Alternatives considered:

- Full camera calibration and homography per camera.
- Pixel-level heatmaps stored directly from frames.
- Zone assignment based only on camera ID.

I rejected full calibration because the challenge data and time constraints do not justify that setup cost. I rejected raw pixel heatmaps because they are harder to connect to conversion. I kept camera-level fallback mappings for resilience, but the primary path is polygon-based because it gives better zone attribution when layout metadata exists.

The tradeoff is that zone boundaries are approximate. That is acceptable for conversion and funnel analytics because the business question is about department-level behavior, not exact indoor positioning.

## Event Model

The event model is the core architectural choice.

Instead of storing every frame detection, the pipeline writes line-delimited JSON events with:

- `store_id`
- `camera_id`
- `visitor_id`
- `event_type`
- `timestamp`
- `zone_id`
- `dwell_ms`
- `is_staff`
- `confidence`
- `metadata`

I chose business events because they are the right abstraction for the questions the system answers. A funnel stage does not need all frames; it needs to know whether a session entered, visited a zone, reached billing, and converted.

Alternatives considered:

- Store every detection row.
- Store raw video frames and compute analytics later.
- Push events through Kafka or another broker.

Raw detections would preserve more information, but they would make every downstream metric noisier and more expensive to explain. Raw frames are even heavier and raise privacy/storage concerns. A broker would make sense for a live production rollout, but for this challenge it would add operational weight without improving conversion accuracy.

The accepted tradeoff is that some frame-level detail is discarded. I accepted that because the retained events are closer to the business truth the reviewer needs to score.

## Session Architecture

Sessions are built in `app.ingestion.update_sessions`. On `ENTRY` or `REENTRY`, the system creates a `visitor_sessions` row. On `EXIT`, it closes the latest open session and calculates total dwell. On zone and billing events, it appends zone visits and marks whether the session reached billing.

Funnel and conversion metrics use sessions rather than events:

```text
STORE_ENTRY      sessions that entered
ZONE_VISIT       sessions with at least one named zone
BILLING_APPROACH sessions that reached CASH_COUNTER
PURCHASE         sessions matched to a POS transaction
```

This matters because raw event counting would be wrong. A single shopper can dwell in one area, leave and return to the same zone, or trigger multiple billing events. Counting events would inflate traffic and make conversion rate meaningless.

Alternatives considered:

- Count distinct visitor IDs directly from events.
- Build sessions only at query time.
- Use long-lived identity tracking across all cameras and days.

Direct visitor ID counting is fragile because detector IDs can reset. Query-time sessions keep ingestion simpler but make every analytics query more complex and slower. Long-lived identity tracking would raise privacy concerns and would not be reliable from the provided data.

The current design accepts a simpler session projection. It is good enough for same-day store analytics and easier to reason about during review.

## Re-Entry Handling

Re-entry matters because it directly affects the denominator of conversion rate. If a customer steps out and returns, counting them as a new visitor lowers conversion artificially. If two different customers are merged, conversion can be inflated.

`pipeline.appearance.AppearanceReentryMatcher` handles this with lightweight appearance signatures. When a track exits, the matcher stores a recent signature made from:

- HSV color histogram from the torso area.
- Bounding box aspect ratio.
- Normalized bounding box size.
- Exit position.
- Exit timestamp.

When a new track appears, the matcher compares it against recent exits within a ten-minute window. The score weights color at 50%, size/aspect at 30%, and position at 20%. If the score crosses the threshold, the visitor ID is reused and the event becomes `REENTRY`.

Alternatives considered:

- Treat every new track as a new visitor.
- Use deep person re-identification.
- Use face recognition.

Counting every new track as new would damage conversion rate. Deep re-ID would be more powerful but requires more compute, more tuning, and more assumptions about camera quality. Face recognition was rejected because it is unnecessary for the business metric and introduces privacy issues.

The tradeoff is that re-entry matching is best-effort. It can fail under clothing similarity, occlusion, or long gaps. The current implementation is intentionally scoped to short-window continuity within the pipeline run, which is appropriate for challenge analytics but not a complete identity system.

## Staff Exclusion

Staff movement can severely distort offline conversion rate. Staff may enter repeatedly, move through many zones, stand near billing, and never correspond to a purchase. If included, they inflate visitors, dwell, queue activity, and zone engagement.

`pipeline.staff_detector.StaffDetector` uses a weighted heuristic model:

- Duration in store: 45%
- Diversity of zones visited: 35%
- Billing interactions: 15%
- Uniform-color prior: 5%

The detector also has a guardrail: a person cannot be marked as staff until a minimum observation period passes. This avoids marking normal shoppers as staff too early.

Alternatives considered:

- Do not exclude staff.
- Use only uniform color.
- Require labeled staff training data.

Not excluding staff makes the main metric unreliable. Uniform-only detection is brittle under lighting changes and customer clothing. A trained classifier would require labeled data that the repository does not have.

The accepted tradeoff is false negatives. Some staff may remain counted as customers if they are seen briefly. I preferred that over aggressive exclusion, because incorrectly removing real customers would also damage conversion rate.

## POS Correlation And Conversion

The system does not attempt identity-based purchase attribution. POS data has transactions, store IDs, timestamps, and product fields; it does not identify the person in the camera.

`pipeline.pos_correlator.correlate_transactions_to_sessions` matches each transaction to the nearest eligible non-staff session that:

- belongs to the same store,
- reached billing,
- overlaps the transaction window within a tolerance,
- has not already consumed another transaction.

This makes conversion explainable without pretending to know more than the data allows.

Alternatives considered:

- Attribute every POS transaction to the nearest store visitor.
- Require exact customer identity.
- Ignore POS and use billing-zone reach as purchase.

Nearest visitor without billing would over-credit random sessions. Exact identity is unavailable and not privacy-friendly. Billing reach is useful intent, but it is not a purchase. The current design accepts approximate attribution and makes the approximation visible through the session/POS model.

## Analytics Layer

The analytics layer is intentionally built from database queries over events and sessions.

`app.metrics` calculates unique visitors, conversion rate, average dwell, queue depth, abandonment rate, zone metrics, estimated engagement, and analytics confidence.

`app.funnel` calculates the conversion funnel from `visitor_sessions`, explicitly excluding staff and re-entry sessions from the entry denominator.

`app.heatmap` loads expected zones from `data/store_layout.json`, calculates visit and dwell scores, and marks confidence lower when sessions or zone coverage are sparse.

`app.anomalies` checks for queue spikes, conversion drops, dead zones, stale feeds, hotspot congestion, and low-confidence event ratios.

`app.insights` combines metrics, funnel, heatmap, and anomalies into a short business summary and recommended action.

I kept these as separate route modules because each one answers a different reviewer question. A single generic analytics endpoint would be harder to test and harder to explain. The tradeoff is some repeated query logic, but the boundaries are clear and match the dashboard pages.

## Handling Real Retail Edge Cases

### Re-entry

Handled through short-window appearance matching and `REENTRY` events. Re-entry sessions are tracked separately so the funnel can avoid inflating first-time store entries. The limitation is that this is not durable cross-day identity and is not meant to be.

### Staff movement

Handled by the staff detector and by filtering `is_staff = FALSE` in metrics, funnel, heatmap, POS correlation, and anomaly queries. The limitation is that short staff appearances may not be classified quickly enough.

### Group entry

Group entry is handled indirectly by person detection and tracking. If multiple people enter together and the detector separates them, each gets its own visitor ID and session. The accepted limitation is that heavy overlap at the entrance can merge or miss people. The system favors session-level correction and confidence reporting over trying to solve group identity perfectly.

### Occlusion

ByteTrack helps preserve track continuity during short occlusions. The pipeline also waits for several missing frames before emitting `EXIT`. If a person disappears longer than the threshold, the track closes and a later appearance may become a re-entry if the appearance signature matches.

### Sparse traffic

Sparse traffic makes percentages unstable. The heatmap and metrics endpoints lower confidence when total sessions or active zones are low. This prevents a single shopper from making a zone look like a strong business pattern.

### Billing visibility limitations

Billing reach is inferred from `CASH_COUNTER` zone events and `BILLING_QUEUE_JOIN`. Conversion is only marked after POS correlation. If the billing camera misses activity, sessions may be under-attributed. I chose under-attribution over pretending every billing approach is a purchase.

### Low-confidence detections

Low-confidence events are not dropped at the emitter. They are preserved with confidence values so downstream analytics can report confidence and detect low-confidence ratios. Dropping them early would hide useful uncertainty.

## Failure Modes Considered

Missing model dependencies: the detector can run in synthetic fallback mode so API and dashboard behavior remain testable. This is for evaluation continuity, not a claim of CV accuracy.

No events from a clip: the pipeline emits a small fallback story after a zero-event run. This protects the demo path, while the admin/debug output still reports the generated artifact.

Duplicate ingestion: events have UUIDs and a unique database constraint. Ingestion checks existing event IDs and also detects near-duplicate cross-camera events for the same visitor within a five-second window.

Database errors: ingestion rolls back on failure, API database exceptions return `503`, and health endpoints report degraded status.

Stale feeds: health and anomaly endpoints check latest event timestamps and surface stale feed status.

Partial layout metadata: zone mapping can fall back to camera-level mappings, and analytics can still return observed data with coverage notes.

POS mismatch: transactions that cannot be matched to an eligible billing session remain uncorrelated instead of forcing a bad match.

## Engineering Tradeoffs

### Event architecture vs frame storage

I chose event storage because conversion, funnel, and heatmap analytics are event/session questions. Frame storage would preserve more data but would make the system heavier, less private, and harder to evaluate quickly. The accepted loss is that frame-level debugging after emission is limited.

### Session accuracy vs identity accuracy

The system optimizes for useful sessions, not perfect identity. Deep cross-camera identity would be expensive and privacy-sensitive. The current approach uses tracker IDs, appearance re-entry matching, and session projection. The accepted risk is occasional split or merged sessions in difficult footage.

### Simplicity vs model accuracy

YOLOv8 plus ByteTrack is a pragmatic baseline. More complex models could help in crowded scenes, but the challenge is not a detection benchmark. I chose a model path that can run locally and leave enough engineering time for ingestion, sessions, POS attribution, dashboarding, and failure handling.

### PostgreSQL vs SQLite

PostgreSQL was selected because ingestion and analytics run concurrently, events include JSONB metadata, and indexes matter for time-window queries. SQLite would be easier to start, but less representative of a production analytics service. Docker Compose absorbs most of PostgreSQL's setup cost.

### JSONL handoff vs message broker

JSONL is simple, inspectable, and works well for offline clips. Kafka, Redis Streams, or another broker would be reasonable for real-time production ingestion, but they would add moving parts without improving this challenge's core metric. The accepted tradeoff is that the current pipeline is batch/offline first.

### Rule-based insights vs LLM-generated insights

The application keeps insights and anomalies rule-based. `docker-compose.yml` includes optional LLM configuration, but the default mode is rules and the LLM is not required for correctness. I chose this because the reviewer needs deterministic, defensible metrics. Generated narrative can help presentation, but it should not decide conversion or anomaly truth.

### Demo seeding vs only real clip processing

The admin API supports deterministic demo seeding and actual pipeline runs. Demo seeding exists because review environments can vary in compute and video-processing speed. The tradeoff is that seeded data must be clearly treated as a demonstration path, while the pipeline path remains available for CCTV-derived events.

## Production Thinking

This is still a challenge submission, but several production concerns are reflected in the code:

- Alembic manages schema creation.
- Docker Compose brings up PostgreSQL, API, and dashboard together.
- Event IDs and database constraints support idempotent event inserts.
- Ingestion rolls back on database failure.
- Health endpoints report database connectivity and event freshness.
- Admin debug endpoints expose recent events, low-confidence counts, pipeline status, and artifact paths.
- The in-memory event bus supports live dashboard updates within a single API instance.
- Tests cover event schema, event ID uniqueness, zone mapping, staff detection, POS correlation, duplicate ingestion, rollback behavior, session-based funnel calculation, empty metrics, and journey reconstruction.

There are also honest limits:

- The in-memory task store and event bus are not multi-instance durable.
- The session projection is built during ingestion and is not a full event-sourced replay engine.
- Cross-camera identity is heuristic, not guaranteed.
- Heatmap conversion by zone is limited; conversion is currently session/POS-based, not exact product-zone attribution.

Those limits are acceptable for the challenge scope and are visible in the implementation.

## AI-Assisted Decisions

AI was useful as a sparring partner for edge cases and documentation structure. It helped surface questions like "what happens on re-entry?", "how should staff affect the denominator?", and "how does a reviewer trace conversion back to observed behavior?"

I did not accept every AI suggestion. Suggestions that would have made the system look more impressive but less practical were rejected:

- Face recognition was rejected because it is unnecessary for offline conversion and creates privacy risk.
- Deep re-identification was rejected because the challenge needs session-level analytics, not biometric identity.
- Kafka-style streaming was rejected because the implementation is offline clip processing with JSONL ingestion.
- Raw frame storage was rejected because it does not improve the reviewer-facing conversion metric enough to justify the storage and privacy cost.
- LLM-driven analytics were rejected as the default because conversion, anomalies, and insights should be deterministic and explainable.

The final architecture is intentionally plain. AI helped widen the option set, but the implementation choices were made around the actual challenge metric, the available data, and what could be defended in code.

## Why This Architecture Fits The Challenge

The challenge is about offline store conversion, so the architecture starts with visitor sessions and purchase attribution rather than model novelty.

Visitor counting is handled through entry/re-entry events and session creation. Staff exclusion protects the denominator. Zone and billing events build the middle of the funnel. POS correlation turns billing-eligible sessions into purchase sessions. The dashboard then shows conversion, funnel drop-off, heatmap behavior, and anomalies with enough traceability for review.

This structure fits the evaluation criteria because it is:

- Functionally grounded: the implemented API and dashboard compute the metrics directly from stored events and sessions.
- Explainable: journey replay, recent events, confidence fields, and coverage notes show where numbers came from.
- Ambiguity-aware: the system does not pretend to know exact identity or exact purchase attribution when the data does not support it.
- Production-minded: Docker, migrations, validation, rollback handling, health checks, and tests are present.
- Business-oriented: every major component exists to improve visitor count, session accuracy, funnel accuracy, conversion accuracy, or operational usefulness.

## Future Improvements

The next improvements should strengthen the same metric rather than add unrelated complexity:

- Add a replay job that rebuilds `visitor_sessions` from `events` to make the projection fully recoverable.
- Persist re-entry appearance snapshots for longer batch runs while keeping them non-biometric and time-limited.
- Add per-camera calibration tools for better zone mapping where layout polygons are known.
- Improve group-entry handling with entrance-line crossing logic and short temporal clustering.
- Add stronger POS attribution confidence scores instead of a binary converted flag.
- Move the in-memory task store and event bus to Redis if the API runs with multiple workers.
- Add historical baselines by hour and weekday so anomalies compare against the right retail context.
- Expand tests around duplicate session projection, sparse-camera behavior, and billing under-visibility.

These are extensions of the current design, not replacements for it. The core shape should remain event-driven, session-based, privacy-preserving, and explainable.
