from alembic import op
import sqlalchemy as sa

revision = "0004_settings"
down_revision = "0003_scenarios"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("app_settings", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("payload", sa.Text(), nullable=False))


def downgrade():
    op.drop_table("app_settings")
