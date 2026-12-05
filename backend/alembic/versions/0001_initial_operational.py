"""Non-destructive schema sync and operational tables

Revision ID: 0001_initial_operational
Revises:
Create Date: 2026-12-06
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from app.core.database import Base
import app.models  # noqa: F401

revision: str = "0001_initial_operational"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    # 1. Non-destructively ensure all ORM tables exist
    Base.metadata.create_all(bind=bind)

    # 2. Safely add new columns to existing 'fields' table if missing
    if inspector.has_table("fields"):
        existing_cols = {col["name"] for col in inspector.get_columns("fields")}

        if "residue_source" not in existing_cols:
            op.add_column(
                "fields",
                sa.Column(
                    "residue_source",
                    sa.String(length=30),
                    nullable=False,
                    server_default="estimated",
                ),
            )
        if "confirmed_residue_kg" not in existing_cols:
            op.add_column(
                "fields",
                sa.Column("confirmed_residue_kg", sa.Integer(), nullable=True),
            )
        if "remaining_residue_kg" not in existing_cols:
            op.add_column(
                "fields",
                sa.Column("remaining_residue_kg", sa.Integer(), nullable=True),
            )
        if "priority" not in existing_cols:
            op.add_column(
                "fields",
                sa.Column(
                    "priority",
                    sa.Integer(),
                    nullable=False,
                    server_default="1",
                ),
            )
        if "updated_at" not in existing_cols:
            op.add_column(
                "fields",
                sa.Column(
                    "updated_at",
                    sa.DateTime(timezone=True),
                    server_default=sa.func.now(),
                    nullable=True,
                ),
            )

    # 3. Enable RLS on all tables when running against PostgreSQL
    if bind.dialect.name == "postgresql":
        for table in Base.metadata.sorted_tables:
            table_name = bind.dialect.identifier_preparer.format_table(table)
            op.execute(sa.text(f"ALTER TABLE {table_name} ENABLE ROW LEVEL SECURITY"))


def downgrade() -> None:
    # Non-destructive policy: do not drop existing core tables on downgrade.
    pass
