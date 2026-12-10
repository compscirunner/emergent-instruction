"""model pool assignments and provenance (CR-002 slice 2)

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-05 22:00:00

No backfill: rounds that ran before the pool existed keep NULL provenance (unknown), never a
fabricated assignment (CR-002 §12, AC2-01).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "model_assignments",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("round_id", sa.String(length=32), nullable=False),
        sa.Column("participant_id", sa.String(length=32), nullable=False),
        sa.Column("model_id", sa.String(length=40), nullable=False),
        sa.Column("pool_version", sa.String(length=16), nullable=False),
        sa.Column("policy", sa.String(length=24), nullable=False),
        sa.Column("seed", sa.String(length=64), nullable=False),
        sa.Column("assigned_at", sa.Float(), nullable=False),
        sa.Column("switched_from", sa.String(length=40), nullable=True),
        sa.Column("switch_reason", sa.String(length=24), nullable=True),
        sa.Column("switched_at", sa.Float(), nullable=True),
        sa.ForeignKeyConstraint(["participant_id"], ["participants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["round_id"], ["rounds.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("round_id", "participant_id"),
    )
    with op.batch_alter_table("model_assignments", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_model_assignments_participant_id"), ["participant_id"], unique=False
        )
        batch_op.create_index(
            batch_op.f("ix_model_assignments_round_id"), ["round_id"], unique=False
        )
    with op.batch_alter_table("participants", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("ai_scope", sa.String(length=8), server_default="any", nullable=False)
        )
    with op.batch_alter_table("rounds", schema=None) as batch_op:
        batch_op.add_column(sa.Column("pool_version", sa.String(length=16), nullable=True))
    with op.batch_alter_table("dialogue_turns", schema=None) as batch_op:
        batch_op.add_column(sa.Column("pool_model", sa.String(length=40), nullable=True))
    with op.batch_alter_table("usage_records", schema=None) as batch_op:
        batch_op.add_column(sa.Column("pool_model", sa.String(length=40), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("usage_records", schema=None) as batch_op:
        batch_op.drop_column("pool_model")
    with op.batch_alter_table("dialogue_turns", schema=None) as batch_op:
        batch_op.drop_column("pool_model")
    with op.batch_alter_table("rounds", schema=None) as batch_op:
        batch_op.drop_column("pool_version")
    with op.batch_alter_table("participants", schema=None) as batch_op:
        batch_op.drop_column("ai_scope")
    with op.batch_alter_table("model_assignments", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_model_assignments_round_id"))
        batch_op.drop_index(batch_op.f("ix_model_assignments_participant_id"))
    op.drop_table("model_assignments")
