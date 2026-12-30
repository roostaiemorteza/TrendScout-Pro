from dataclasses import asdict
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from trendscout_pro.domain.validation import MONEY_FIELDS, RATE_FIELDS
from trendscout_pro.domain.pricing import calculate_pricing
from .database import Marketplace, Product
from .schemas import ProductData

MAX_INTEGER = 2**63 - 1


def scaled(value: Decimal, factor: int) -> int:
    result = value * factor
    if result != result.to_integral_value() or abs(result) > MAX_INTEGER:
        raise ValueError("Value cannot be represented as a signed 64-bit scaled integer.")
    return int(result)


def to_data(product: Product, marketplace: Marketplace) -> ProductData:
    values = {field: str(Decimal(getattr(product, field)) / (100 if field in MONEY_FIELDS else 1000000)) for field in MONEY_FIELDS + RATE_FIELDS}
    return ProductData(sku=product.sku, marketplace=marketplace.name, product_name=product.product_name, category=product.category, quantity_sold=product.quantity_sold, **values)


def product_response(product: Product, marketplace: Marketplace) -> dict:
    data = to_data(product, marketplace).model_dump(mode="json")
    return {"id": product.id, **data, "created_at": product.created_at.isoformat() + ("Z" if product.created_at.tzinfo is None else ""), "updated_at": product.updated_at.isoformat() + ("Z" if product.updated_at.tzinfo is None else "")}


def find_product(session: Session, product_id: int):
    row = session.execute(select(Product, Marketplace).join(Marketplace).where(Product.id == product_id)).first()
    if row is None:
        raise HTTPException(404, "Product not found.")
    return row


def save_product(session: Session, data: ProductData, product: Product | None = None):
    domain = data.domain()
    marketplace_name, sku = domain.identity
    marketplace = session.scalar(select(Marketplace).where(Marketplace.name == marketplace_name))
    if marketplace is None:
        marketplace = Marketplace(name=marketplace_name)
        session.add(marketplace)
        session.flush()
    if product is None:
        product = Product()
        session.add(product)
    product.marketplace_id = marketplace.id
    product.sku = sku
    product.product_name = data.product_name
    product.category = data.category
    product.quantity_sold = data.quantity_sold
    for field in MONEY_FIELDS + RATE_FIELDS:
        setattr(product, field, scaled(getattr(data, field), 100 if field in MONEY_FIELDS else 1000000))
    session.flush()
    return product, marketplace


def pricing_response(data: ProductData, target: str | None = None):
    domain = data.domain()
    if target is not None:
        from dataclasses import replace
        domain = replace(domain, target_margin=Decimal(target))
    result = asdict(calculate_pricing(domain))
    return {key: str(value) if isinstance(value, Decimal) else value.value if hasattr(value, "value") else value for key, value in result.items()}
