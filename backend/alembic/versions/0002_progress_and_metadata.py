"""Add progress tracking columns/table and optimization metadata

Revision ID: 0002_progress_and_metadata
Revises: 0001_initial_operational
Create Date: 2026-12-06
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from app.core.database import Base
import app.models  # noqa: F401

revision: str = "0002_progress_and_metadata"
down_revision: Union[str, Sequence[str], None] = "0001_initial_operational"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    # Ensure new tables like collection_progress_events exist
    Base.metadata.create_all(bind=bind)

    if inspector.has_table("optimization_runs"):
        cols = {c["name"] for c in inspector.get_columns("optimization_runs")}
        if "weather_restricted_hours" not in cols:
            op.add_column(
                "optimization_runs",
                sa.Column(
                    "weather_restricted_hours",
                    sa.JSON(),
                    nullable=False,
                    server_default=sa.text("'[]'"),
                ),
            )
        if "use_osrm" not in cols:
            op.add_column(
                "optimization_runs",
                sa.Column(
                    "use_osrm",
                    sa.Boolean(),
                    nullable=False,
                    server_default=sa.text("false"),
                ),
            )

    if inspector.has_table("collection_tasks"):
        cols = {c["name"] for c in inspector.get_columns("collection_tasks")}
        for col_name in ("baled_kg", "loaded_kg", "delivered_kg"):
            if col_name not in cols:
                op.add_column(
                    "collection_tasks",
                    sa.Column(
                        col_name,
                        sa.Integer(),
                        nullable=False,
                        server_default="0",
                    ),
                )

    if inspector.has_table("transportation_trips"):
        cols = {c["name"] for c in inspector.get_columns("transportation_trips")}
        for col_name in ("pickup_kg", "delivered_kg"):
            if col_name not in cols:
                op.add_column(
                    "transportation_trips",
                    sa.Column(
                        col_name,
                        sa.Integer(),
                        nullable=False,
                        server_default="0",
                    ),
                )

    # Carefully backfill NULL remaining_residue_kg while preserving genuine 0 values
    if inspector.has_table("fields"):
        field_cols = {c["name"] for c in inspector.get_columns("fields")}
        if "remaining_residue_kg" in field_cols:
            op.execute(
                sa.text(
                    "UPDATE fields SET remaining_residue_kg = residue_kg "
                    "WHERE remaining_residue_kg IS NULL"
                )
            )

    if bind.dialect.name == "postgresql":
        op.execute(
            sa.text("ALTER TABLE collection_progress_events ENABLE ROW LEVEL SECURITY")
        )


def downgrade() -> None:
    pass
