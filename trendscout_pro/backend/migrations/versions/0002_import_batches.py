from alembic import op
import sqlalchemy as sa

revision = "0002_import_batches"
down_revision = "0001_products"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("import_batches", sa.Column("id", sa.String(), primary_key=True), sa.Column("filename", sa.String(), nullable=False), sa.Column("format", sa.String(), nullable=False), sa.Column("status", sa.String(), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.Column("payload", sa.Text(), nullable=False))
    op.create_index("ix_import_batches_created_at", "import_batches", ["created_at"])


def downgrade():
    op.drop_index("ix_import_batches_created_at", table_name="import_batches")
    op.drop_table("import_batches")
