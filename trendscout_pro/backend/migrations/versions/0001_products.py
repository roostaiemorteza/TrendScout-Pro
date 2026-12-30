from alembic import op
import sqlalchemy as sa

revision = "0001_products"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("marketplaces", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("name", sa.String(), nullable=False, unique=True))
    op.create_table("products", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("marketplace_id", sa.Integer(), sa.ForeignKey("marketplaces.id"), nullable=False), sa.Column("sku", sa.String(), nullable=False), sa.Column("product_name", sa.String(), nullable=False), sa.Column("category", sa.String(), nullable=False), *[sa.Column(name, sa.BigInteger(), nullable=False) for name in ("selling_price_gross", "purchase_cost_net", "shipping_cost_net", "packaging_cost_net", "other_cost_net", "vat_rate", "commission_rate", "target_margin")], sa.Column("quantity_sold", sa.Integer(), nullable=True), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False), sa.UniqueConstraint("marketplace_id", "sku"))
    for name in ("marketplace_id", "sku", "product_name", "category"):
        op.create_index(f"ix_products_{name}", "products", [name])


def downgrade():
    op.drop_table("products")
    op.drop_table("marketplaces")
