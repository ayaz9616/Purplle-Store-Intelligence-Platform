# ASSUMPTIONS.md

[Back to README](../README.md)

# Assumptions, Constraints, and Known Limitations

## Why these assumptions exist

This challenge starts with raw CCTV footage and expects meaningful business metrics at the end. Since perfect information is not available, some assumptions are necessary.

The goal of this project is not perfect person tracking. The goal is to produce reliable and explainable store analytics while handling real-world retail scenarios such as re-entry, staff movement, crowded scenes, and incomplete visibility.

---

## Dataset assumptions

### CCTV footage

The provided clips are assumed to be representative of normal store activity during the recorded period.

The system assumes:

* Entry cameras provide the most reliable signal for visitor counting.
* Main-floor cameras provide customer movement and zone engagement information.
* Billing-area cameras provide the strongest signal for purchase intent.
* Cameras belonging to the same store are reasonably time-aligned.

### Store layout

Store zones are treated as business-defined areas rather than precise physical measurements.

The objective is to understand customer behaviour inside a zone, not exact physical positioning.

---

## Analytics assumptions

### Session-based tracking

The system treats a visitor session as the main unit of analysis.

This helps avoid inflated metrics caused by duplicate detections and aligns better with business questions such as:

* How many people visited?
* How many reached billing?
* How many completed a purchase?

### Purchase attribution

The dataset does not contain customer identities in POS records.

To estimate conversion, the system associates transactions with visitors who were recently observed in the billing area within the same store.

This follows the challenge requirements and provides a reasonable approximation of purchase behaviour.

### Confidence handling

Low-confidence observations are not silently discarded.

Instead, confidence values are preserved so that downstream analytics remain transparent and explainable.

---

## Operational assumptions

### Processing model

The primary workflow is asynchronous processing of CCTV footage rather than direct real-time video analysis.

This approach was chosen because it:

* Produces deterministic results
* Makes debugging easier
* Simplifies evaluation and testing
* Keeps the architecture straightforward

The same event pipeline can be adapted for real-time streams if required.

### Deployment

The expected execution environment is Docker.

The project assumes reviewers will run the system using:

```bash
docker compose up
```

with no additional setup steps.

---

## Privacy assumptions

The system is intentionally designed without customer identification.

Specifically:

* No face recognition
* No biometric analysis
* No customer identity database
* No attempt to identify individuals across days

Visitor tracking exists only for analytics within a session.

---

## Known limitations

### Cross-camera identity matching

Maintaining the same identity across multiple camera views is difficult, especially when people are partially occluded or temporarily disappear from view.

The system uses practical heuristics to improve continuity, but perfect cross-camera tracking is not guaranteed.

### Conversion estimation

Conversion depends on billing-area visibility and POS correlation.

If billing activity is not clearly visible, conversion confidence may decrease even when visitor counting remains accurate.

### Sparse traffic periods

During very quiet periods, zone-level metrics can become less stable because they are based on a smaller number of visitor sessions.

Store-level metrics are generally more reliable than fine-grained zone analytics in these situations.

### Production-scale deployment

This implementation is designed for the challenge dataset.

A larger deployment would likely require:

* More scalable storage
* Distributed processing
* Stronger monitoring and alerting infrastructure

These concerns are outside the scope of the challenge but were considered during the design.

---

## What this implementation prioritizes

The current build focuses on:

* Reliable visitor counting
* Session-based analytics
* Handling common retail edge cases
* Explainable business metrics
* Production-ready APIs
* Deterministic and reproducible results
* Privacy-preserving analytics

Where a trade-off was required, preference was given to consistency, explainability, and business usefulness over maximum computer vision complexity.
