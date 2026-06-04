"""Initial schema

Revision ID: 001_initial_schema
Revises: 
Create Date: 2026-05-30

"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision = "001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "events",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("event_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("store_id", sa.String(length=50), nullable=False),
        sa.Column("camera_id", sa.String(length=50), nullable=False),
        sa.Column("visitor_id", sa.String(length=50), nullable=False),
        sa.Column("event_type", sa.String(length=50), nullable=False),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("zone_id", sa.String(length=50), nullable=True),
        sa.Column("dwell_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_staff", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column(
            "metadata",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "ingested_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
        sa.UniqueConstraint("event_id", name="uq_events_event_id"),
    )

    op.create_index("idx_events_store_ts", "events", ["store_id", "timestamp"], unique=False)
    op.create_index("idx_events_visitor", "events", ["visitor_id", "store_id"], unique=False)
    op.create_index("idx_events_type", "events", ["event_type", "store_id"], unique=False)
    op.create_index("idx_events_event_id", "events", ["event_id"], unique=False)

    op.create_table(
        "visitor_sessions",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("session_id", sa.String(length=50), nullable=False),
        sa.Column("store_id", sa.String(length=50), nullable=False),
        sa.Column("visitor_id", sa.String(length=50), nullable=False),
        sa.Column("entry_ts", sa.DateTime(timezone=True), nullable=False),
        sa.Column("exit_ts", sa.DateTime(timezone=True), nullable=True),
        sa.Column("total_dwell_ms", sa.Integer(), nullable=True),
        sa.Column("is_converted", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
        sa.Column("conversion_ts", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_staff", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
        sa.Column(
            "zones_visited",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("reached_billing", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
        sa.Column("is_reentry", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
        sa.UniqueConstraint("session_id", name="uq_sessions_session_id"),
    )

    op.create_index("idx_sessions_store_ts", "visitor_sessions", ["store_id", "entry_ts"], unique=False)

    op.create_table(
        "pos_transactions",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("store_id", sa.String(length=50), nullable=False),
        sa.Column("transaction_id", sa.String(length=100), nullable=False),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("basket_value", sa.Numeric(10, 2), nullable=True),
        sa.Column("correlated_session_id", sa.String(length=50), nullable=True),
        sa.Column("order_date", sa.Date(), nullable=True),
        sa.Column("brand_name", sa.String(length=100), nullable=True),
        sa.Column("dep_name", sa.String(length=100), nullable=True),
        sa.Column("sub_category", sa.String(length=200), nullable=True),
        sa.UniqueConstraint("transaction_id", name="uq_pos_transaction_id"),
    )

    op.create_table(
        "anomalies",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("store_id", sa.String(length=50), nullable=False),
        sa.Column("anomaly_type", sa.String(length=100), nullable=False),
        sa.Column("severity", sa.String(length=20), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("suggested_action", sa.Text(), nullable=True),
        sa.Column(
            "detected_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "metadata",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )


def downgrade() -> None:
    op.drop_table("anomalies")
    op.drop_table("pos_transactions")
    op.drop_index("idx_sessions_store_ts", table_name="visitor_sessions")
    op.drop_table("visitor_sessions")

    op.drop_index("idx_events_event_id", table_name="events")
    op.drop_index("idx_events_type", table_name="events")
    op.drop_index("idx_events_visitor", table_name="events")
    op.drop_index("idx_events_store_ts", table_name="events")
    op.drop_table("events")
