"""renumber enrollment codes into a sequential series

Revision ID: o3p4q5r6s7t8
Revises: n2o3p4q5r6s7
"""

from alembic import op
import sqlalchemy as sa

revision = "o3p4q5r6s7t8"
down_revision = "n2o3p4q5r6s7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(
        sa.text("SELECT id FROM enrollments ORDER BY created_at ASC, id ASC")
    ).fetchall()
    for index, row in enumerate(rows, start=1):
        bind.execute(
            sa.text("UPDATE enrollments SET enrollment_code = :code WHERE id = :id"),
            {"code": f"TMP-ENR-{index:06d}", "id": row[0]},
        )
    for index, row in enumerate(rows, start=1):
        bind.execute(
            sa.text("UPDATE enrollments SET enrollment_code = :code WHERE id = :id"),
            {"code": f"ENR-{index:04d}", "id": row[0]},
        )


def downgrade() -> None:
    # Irreversible data normalization.
    pass
