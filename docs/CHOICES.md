# Engineering Choices and Tradeoffs

[Back to README](../README.md)

This file is the decision log for the implementation. It is not a summary of the system. I wrote it to show which options I considered, what I rejected, and what I accepted as the cost of keeping the offline conversion metric trustworthy.

## 1. Detection Model Choice

I used `YOLOv8` for person detection and Ultralytics tracking with `ByteTrack`.

The obvious alternatives were a heavier detector, `DeepSORT`, or a custom re-identification stack. I looked at those options, and AI also pushed in that direction at first, mostly because it sounded cleaner on paper. I rejected it because the challenge does not reward detector complexity. It rewards whether visitor counts, sessions, and conversion can be defended.

`YOLOv8s.pt` fit the job because it runs inside the supplied container, gives a usable person signal, and integrates cleanly with the existing tracking path. `ByteTrack` was enough to keep short-lived identities stable without adding another model family to tune. That mattered more than chasing a more complicated tracker.

The tradeoff I accepted was weaker identity continuity in crowded or partially occluded scenes. I am fine with that because the rest of the pipeline is session-based. A few missed track merges are less damaging than a slow or fragile model stack that makes the whole submission hard to run and hard to explain.

The business impact is direct: if tracking is too brittle, visitor count becomes noisy, re-entry gets misread, and conversion rate moves for the wrong reasons. I chose the simpler stack because it keeps the denominator more stable.

## 2. Event Schema Design

I chose to turn detections into business events instead of keeping raw detections or frame dumps.

The alternatives were:

- store raw detections and derive everything later,
- keep full frames and replay them for analytics,
- use a minimal event schema with just visitor and timestamp,
- or make the schema so detailed that every frame nuance was preserved.

Raw detections and frame storage would keep more data, but they would also make the business metric harder to defend. A reviewer does not need every frame to understand whether a session entered, reached billing, or purchased. On the other hand, an overly minimal schema would not support heatmaps or anomaly logic without guessing later.

I settled on events such as `ENTRY`, `EXIT`, `ZONE_ENTER`, `ZONE_DWELL`, `REENTRY`, and `BILLING_QUEUE_JOIN` because those are the transitions the business actually cares about. `ZONE_EXIT` and `BILLING_QUEUE_ABANDON` are there for the same reason: they make the session story readable when a shopper leaves an area or drops out of the billing flow.

AI suggested keeping the schema even smaller and deriving more later. I rejected that because it would hide too much context. The accepted tradeoff is that the event stream is not a frame archive. That is fine, because the challenge metric is conversion, not video reconstruction.

This choice helps funnels, conversion, heatmaps, and anomalies because each of those outputs is driven by a clean event trail instead of ad hoc frame logic.

## 3. Session-Based Analytics

I compute analytics from sessions, not from raw event counts.

I tried counting events directly while wiring the early funnel, and it immediately made the numbers unstable. A single shopper could trigger multiple zone events, multiple billing touches, and repeated exits. That inflated traffic and made conversion look worse or better depending on how noisy the clip was.

The alternatives were to count raw events, build sessions only at query time, or keep everything event-sourced and do full replay on every request. I chose a stored session projection because it gives the API predictable query behavior and makes the funnel easy to explain to a reviewer.

The tradeoff is that the session table is a projection, not the full truth. If I ever needed to rebuild it from scratch, I would need a replay job. I accepted that because the challenge is not about long-lived event sourcing. It is about getting the session math right for the store day in front of us.

This choice affects the business metric more than almost anything else. Conversion is `purchased sessions / unique visitors`. If the unit of analysis is wrong, the metric is wrong even when the detector is fine.

## 4. Re-Entry Handling

My first pass treated every new track as a new visitor. That was the wrong choice.

It failed fast when I looked at sessions with shoppers stepping out and coming back in. The denominator moved around too much, and conversion dropped for no real business reason. That is when I added the re-entry matcher.

The options were:

- treat every new track as a new visitor,
- use a heavyweight re-identification model,
- use face recognition,
- or use a lightweight appearance match over recent exits.

I chose the lightweight appearance matcher in `pipeline/appearance.py`. It compares a recent exit signature using torso color histogram, bounding-box shape, scale, position, and time window. AI suggested deep re-identification, but I rejected it because session accuracy matters more than person identity here. We do not need to know exactly who the shopper is. We need to avoid double-counting the same visitor when they re-enter.

The accepted tradeoff is that re-entry is approximate. It can miss a match if clothing, occlusion, or timing changes too much. That is still better than forcing every return visit into a new session, which would damage conversion rate and make funnel drop-offs look worse than they are.

## 5. Staff Exclusion

Staff had to be excluded because staff movement is not customer conversion.

The alternatives were to ignore staff entirely, use uniform-only detection, or train a classifier. I chose a hybrid heuristic in `pipeline/staff_detector.py` based on duration, zone diversity, billing activity, and a weak uniform-color prior.

AI suggested a cleaner learned classifier at one point, but I rejected it because I do not have labeled staff data and I did not want a model whose errors I could not explain. Uniform-only detection was also too brittle. Customers wear dark clothes too, and lighting changes can flip the signal.

The tradeoff I accepted is that some staff may still slip through when they are seen briefly. That is a better failure mode than over-filtering real shoppers. A false positive on staff is worse for conversion than a missed staff flag, because it removes a real visitor from the denominator.

This decision matters to the business metric in a very direct way. If staff are counted as customers, unique visitors and zone traffic both become inflated, and conversion becomes harder to trust.

## 6. Zone Mapping

I used polygon-based zone mapping with a bottom-center point on the bounding box.

The alternatives were camera-only mapping, centroid-based mapping, full homography calibration, or pixel heatmaps. I tried a simpler camera-level fallback first, and it was too blunt. It kept the pipeline alive, but it flattened the heatmap into "camera saw something" instead of "this retail zone was active."

The current choice lets the store layout carry the business meaning. The bottom-center point is a good approximation of floor contact, which is what matters for a retail zone hit test. The camera fallback is still there so the pipeline does not fail when layout metadata is incomplete.

AI suggested a full calibration path. I rejected it because the challenge data and scope do not justify that setup cost. The accepted tradeoff is approximate boundaries. That is good enough for zone-level metrics, and it keeps the implementation readable.

This choice affects heatmaps and anomaly detection most. If zone mapping is too loose, the top zone, dead zone, and hotspot logic all start telling the wrong story.

## 7. POS Correlation

I did not try to attribute purchases by identity.

The alternatives were exact identity matching, nearest-visitor matching without conditions, or ignoring POS entirely and treating billing reach as purchase. I chose a deterministic time-window match in `pipeline/pos_correlator.py` that only considers non-staff sessions from the same store that reached billing.

That was the safest option for this data. The dataset does not give me customer identity, so pretending otherwise would have made the conversion story look stronger than it is. AI suggested a looser nearest-visitor match, but I rejected it because it would over-credit the wrong session and make the conversion metric look clean while being wrong.

The tradeoff is that some purchases remain unmatched. I accepted that because the cost of a false positive is worse than the cost of a missed conversion in this challenge. A conservative conversion rate is easier to defend than a guessed one.

This choice keeps the offline conversion metric honest. A session is only marked converted when there is enough evidence to connect it to a POS transaction.

## 8. API And Analytics Structure

I kept ingestion, session updates, and analytics queries separate.

The alternatives were direct detector-to-database queries, query-time reconstruction of everything, or a streaming-first design. I chose event ingestion into PostgreSQL and then separate analytics routes over that stored data.

I also chose PostgreSQL over SQLite. SQLite would have been simpler to start, but the actual workload here has concurrent writes, time-window queries, JSON metadata, and the need for predictable indexing. PostgreSQL fits that better, and Docker Compose makes the setup cost acceptable.

AI tended to push a more streaming-shaped design. I rejected that because this repository is offline clip processing first. A broker would add moving parts without improving the reviewer’s ability to verify the metric. JSONL plus ingestion is simpler to inspect, simpler to debug, and enough for the challenge.

The tradeoff is that the system is not pretending to be a live distributed pipeline. That is intentional. It is a controlled analytics flow that is easier to reason about, and that improves reviewer confidence when they ask where the numbers came from.

## 9. Dashboard And Demo Flow

The dashboard is built as a reviewer tool, not a marketing page.

I considered a single dense overview screen, but that made it harder to separate the review paths. The route-based dashboard pages in `dashboard/` let me keep the overview, analytics, heatmap, funnel, anomalies, and health views focused.

The other choice I made was to keep the dashboard mostly polling-based instead of trying to stream every change live. That keeps the implementation simple and makes the state easier to understand during demo runs. The tradeoff is a little staleness between polls, which is acceptable for a review dashboard.

AI suggested more animated and visually heavy presentation. I rejected most of that because the reviewer needs to inspect evidence, not be impressed by motion. The useful parts are the processing overlay, recent event trace, and clear status labels.

This affects the business metric indirectly by making the pipeline easier to trust. If a reviewer can see the current state, the latest run, and the event trace, the conversion story becomes much easier to verify.

## 10. Confidence And Fallbacks

I kept confidence visible instead of hiding uncertain data.

The alternatives were to drop low-confidence events, hide them from analytics, or just expose a binary good/bad flag. I chose to preserve confidence in the event payload, carry it through ingestion, and use it when scoring coverage and analytics confidence.

That decision came after a debugging pass where I realized that filtering low-confidence events too early made the system look cleaner while actually making it less honest. It hid the uncertainty that the reviewer needs to see, especially in sparse traffic or partial-coverage cases.

AI suggested filtering more aggressively. I rejected that because low confidence is not the same thing as bad data. Sometimes it is just a reminder that the camera view is weak, and the dashboard should say that plainly.

I also kept a synthetic fallback path for the detector. That path is not meant to claim real CV performance. It exists so the system can still produce a usable demo when ML dependencies are unavailable or when a clip yields no events. The tradeoff is obvious: fallback data is not evidence of real detection quality, but it is better than a dead-end review run.

This supports the business metric by keeping the review path running while still signaling uncertainty instead of hiding it.

## 11. Rule-Based Insights

The anomaly and insight layers are rule-based by default.

I did not want LLM-generated business truth. The alternatives were a fully generated summary, a hybrid summary, or a rules-first system with optional narrative. I chose rules-first because conversion, queue risk, dead zones, and stale feeds need to be deterministic and explainable.

There is optional LLM configuration in `docker-compose.yml`, but it is not the thing that decides the metric or the anomaly. AI suggested leaning harder on generated narrative, and I rejected that for the same reason I rejected heavier detection: the reviewer needs a system that can be defended, not a story that sounds polished.

The tradeoff is that the text is less flashy. That is acceptable because the purpose of the insight layer is to explain the store state, not to invent a nicer one.

## 12. Things I Changed After Testing

A few choices changed once I wired the system together:

- I stopped counting raw events for funnel stages because repeated zone and billing events distorted the numbers.
- I stopped treating every track start as a new visitor because re-entry made conversion unstable.
- I kept low-confidence events instead of dropping them because dropping them hid the quality of the camera signal.
- I kept camera-level fallback zone mappings, but only as a backup, because they were too coarse to carry the heatmap story by themselves.

Those were not theoretical adjustments. They came from looking at the data the system actually produced and asking whether I would trust those numbers if I were reviewing the submission myself.

## Final View

The pattern across these choices is simple: I kept the implementation closer to the business question than to the raw detector output.

That meant accepting approximation in tracking, conservative POS attribution, rule-based scoring, and a plain offline pipeline. It also meant rejecting a few attractive ideas that would have made the system look more sophisticated but less believable.

That tradeoff is what makes the offline conversion number defensible.
