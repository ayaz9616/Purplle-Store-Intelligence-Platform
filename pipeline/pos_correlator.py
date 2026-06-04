"""
Point-of-sale transaction and visitor session correlation utilities.

This module links retail transactions with visitor sessions generated
from CCTV analytics, enabling conversion measurement and attribution
across the customer journey.

Core responsibilities:

- Parse and normalize POS transaction exports.
- Represent visitor sessions and transaction records.
- Match transactions to eligible visitor sessions.
- Identify converted customer journeys.
- Support funnel and conversion-rate analytics.

Correlation is performed using a deterministic matching strategy based on:

- Store identity
- Billing-zone reachability
- Session timing
- Transaction timestamp proximity

Transactions are matched to the nearest eligible visitor session within
a configurable tolerance window. Sessions marked as reaching the billing
area are prioritized because they represent the most likely candidates
for purchase attribution.

This lightweight approach provides explainable conversion tracking
without requiring direct integration between CCTV systems and POS
terminals, making it suitable for offline analytics and retrospective
store-performance analysis.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Iterable


@dataclass(frozen=True)
class PosTransaction:
    transaction_id: str
    store_id: str
    timestamp: datetime
    basket_value: Decimal
    order_date: date
    brand_name: str | None = None
    dep_name: str | None = None
    sub_category: str | None = None


@dataclass(frozen=True)
class SessionRecord:
    session_id: str
    store_id: str
    visitor_id: str
    entry_ts: datetime
    exit_ts: datetime | None = None
    reached_billing: bool = False
    is_staff: bool = False
    is_converted: bool = False


@dataclass(frozen=True)
class Correlation:
    transaction_id: str
    session_id: str
    delta_seconds: int


def load_pos_transactions(csv_path: str | Path) -> list[PosTransaction]:
    path = Path(csv_path)
    rows: list[PosTransaction] = []
    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        for raw in reader:
            transaction_id = (
                raw.get("invoice_number")
                or raw.get("transaction_id")
                or raw.get("invoice id")
                or raw.get("order_id")
                or ""
            ).strip()
            if not transaction_id:
                continue

            store_id = (raw.get("store_id") or raw.get("store") or "").strip()
            order_date_raw = (raw.get("order_date") or "").strip()
            order_time_raw = (raw.get("order_time") or "00:00:00").strip()
            if not order_date_raw:
                continue

            timestamp = _parse_pos_timestamp(order_date_raw, order_time_raw)
            basket_value_raw = (raw.get("GMV") or raw.get("basket_value") or raw.get("total_amount") or "0").strip()

            rows.append(
                PosTransaction(
                    transaction_id=transaction_id,
                    store_id=store_id,
                    timestamp=timestamp,
                    basket_value=Decimal(basket_value_raw or "0"),
                    order_date=timestamp.date(),
                    brand_name=_clean_optional(raw.get("brand_name") or raw.get("brand")),
                    dep_name=_clean_optional(raw.get("dep_name") or raw.get("department")),
                    sub_category=_clean_optional(raw.get("sub_category")),
                )
            )
    return rows


def correlate_transactions_to_sessions(
    transactions: Iterable[PosTransaction],
    sessions: Iterable[SessionRecord],
    *,
    tolerance_minutes: int = 45,
) -> tuple[list[Correlation], list[SessionRecord]]:
    tolerance = timedelta(minutes=tolerance_minutes)
    remaining = [session for session in sessions if not session.is_staff]
    correlations: list[Correlation] = []
    updated_sessions: dict[str, SessionRecord] = {session.session_id: session for session in remaining}
    consumed_sessions: set[str] = set()

    for tx in sorted(transactions, key=lambda item: item.timestamp):
        candidates: list[tuple[timedelta, SessionRecord]] = []
        for session in remaining:
            if session.session_id in consumed_sessions:
                continue
            if session.store_id and tx.store_id and session.store_id != tx.store_id:
                continue
            if not session.reached_billing:
                continue

            session_end = session.exit_ts or (session.entry_ts + tolerance)
            if tx.timestamp < session.entry_ts or tx.timestamp > (session_end + tolerance):
                continue

            reference_ts = session.exit_ts or session.entry_ts
            delta = abs(tx.timestamp - reference_ts)
            if delta <= tolerance:
                candidates.append((delta, session))

        if not candidates:
            continue

        candidates.sort(key=lambda item: (item[0], item[1].entry_ts))
        best_delta, best_session = candidates[0]
        consumed_sessions.add(best_session.session_id)
        updated_sessions[best_session.session_id] = replace(best_session, is_converted=True)
        correlations.append(
            Correlation(
                transaction_id=tx.transaction_id,
                session_id=best_session.session_id,
                delta_seconds=int(best_delta.total_seconds()),
            )
        )

    return correlations, list(updated_sessions.values())


def _clean_optional(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value or None


def _parse_pos_timestamp(order_date_raw: str, order_time_raw: str) -> datetime:
    parsed = datetime.strptime(f"{order_date_raw} {order_time_raw}", "%d-%m-%Y %H:%M:%S")
    return parsed.replace(tzinfo=timezone.utc)
