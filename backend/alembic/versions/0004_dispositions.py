"""dispositions and exposure (CR-004)

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-05 19:30:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("responses", schema=None) as batch_op:
        batch_op.add_column(sa.Column("initial_disposition", sa.String(length=24), nullable=True))
        batch_op.add_column(sa.Column("revised_disposition", sa.String(length=12), nullable=True))
        batch_op.add_column(sa.Column("exposure", sa.String(length=24), nullable=True))

    # Backfill from the existing statuses. Nothing new is inferred about anyone's intent:
    # a submitted answer was an answer, an abstention was a pass.
    op.execute(
        "UPDATE responses SET initial_disposition = CASE initial_status "
        "WHEN 'submitted' THEN 'answered' WHEN 'abstained' THEN 'pass' ELSE NULL END"
    )
    op.execute(
        "UPDATE responses SET revised_disposition = CASE "
        "WHEN revised_status = 'submitted' AND revised_unchanged THEN 'retained' "
        "WHEN revised_status = 'submitted' THEN 'changed' "
        "WHEN revised_status = 'abstained' THEN 'pass' ELSE NULL END"
    )
    op.execute(
        "UPDATE responses SET exposure = 'facilitator_prepared' WHERE participant_id IN "
        "(SELECT id FROM participants WHERE is_facilitator) AND initial_status != 'draft'"
    )


def downgrade() -> None:
    with op.batch_alter_table("responses", schema=None) as batch_op:
        batch_op.drop_column("exposure")
        batch_op.drop_column("revised_disposition")
        batch_op.drop_column("initial_disposition")
