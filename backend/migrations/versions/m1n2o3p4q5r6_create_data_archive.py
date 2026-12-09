"""create data archive tables

Revision ID: m1n2o3p4q5r6
Revises: k1a2b3c4d5e6
"""

from alembic import op
import sqlalchemy as sa


revision = "m1n2o3p4q5r6"
down_revision = "k1a2b3c4d5e6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "data_archive_imports",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("data_type", sa.String(length=30), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("created_by_id", sa.Integer(), nullable=True),
        sa.Column("columns", sa.JSON(), nullable=False),
        sa.Column("record_count", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.func.current_timestamp(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["branch_id"], ["branches.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_data_archive_imports_data_type", "data_archive_imports", ["data_type"]
    )
    op.create_index(
        "ix_data_archive_imports_branch_id", "data_archive_imports", ["branch_id"]
    )
    op.create_table(
        "data_archive_records",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("import_id", sa.Integer(), nullable=False),
        sa.Column("row_number", sa.Integer(), nullable=False),
        sa.Column("data", sa.JSON(), nullable=False),
        sa.Column("search_text", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["import_id"], ["data_archive_imports.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_data_archive_records_import_id", "data_archive_records", ["import_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_data_archive_records_import_id", table_name="data_archive_records")
    op.drop_table("data_archive_records")
    op.drop_index("ix_data_archive_imports_branch_id", table_name="data_archive_imports")
    op.drop_index("ix_data_archive_imports_data_type", table_name="data_archive_imports")
    op.drop_table("data_archive_imports")
