from alembic import op
import sqlalchemy as sa

revision = "0003_scenarios"
down_revision = "0002_import_batches"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("pricing_scenarios", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("name", sa.String(), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.Column("snapshot", sa.Text(), nullable=False))


def downgrade():
    op.drop_table("pricing_scenarios")
