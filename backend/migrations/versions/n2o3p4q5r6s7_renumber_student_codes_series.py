"""renumber student codes into a sequential series

Revision ID: n2o3p4q5r6s7
Revises: m1n2o3p4q5r6
"""

from alembic import op
import sqlalchemy as sa

revision = "n2o3p4q5r6s7"
down_revision = "m1n2o3p4q5r6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(
        sa.text("SELECT id FROM students ORDER BY created_at ASC, id ASC")
    ).fetchall()
    # Two-pass update avoids transient unique collisions on student_code.
    for index, row in enumerate(rows, start=1):
        bind.execute(
            sa.text("UPDATE students SET student_code = :code WHERE id = :id"),
            {"code": f"TMP-STU-{index:06d}", "id": row[0]},
        )
    for index, row in enumerate(rows, start=1):
        bind.execute(
            sa.text("UPDATE students SET student_code = :code WHERE id = :id"),
            {"code": f"STU-{index:04d}", "id": row[0]},
        )


def downgrade() -> None:
    # Irreversible data normalization: old random IDs cannot be restored.
    pass
