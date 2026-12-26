"""Persist TMS request admissions across worker restarts."""

import sqlalchemy as sa
from alembic import op

revision = "0001_tms_rate_windows"
down_revision = None
branch_labels = depends_on = None


def upgrade():
    op.create_table(
        "tms_rate_windows",
        sa.Column("fingerprint", sa.String(64), primary_key=True),
        sa.Column("admissions", sa.JSON(), nullable=False),
        sa.Column("blocked_until", sa.Float(), nullable=False),
    )


def downgrade():
    op.drop_table("tms_rate_windows")
