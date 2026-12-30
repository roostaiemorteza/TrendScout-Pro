from decimal import Decimal
from pydantic import BaseModel, ConfigDict, Field, field_validator

from trendscout_pro.domain.models import ProductInput
from trendscout_pro.domain.validation import validate_product


class ProductData(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sku: str
    marketplace: str
    product_name: str = Field(min_length=1, max_length=500)
    category: str = Field(min_length=1, max_length=200)
    selling_price_gross: Decimal
    purchase_cost_net: Decimal
    shipping_cost_net: Decimal
    packaging_cost_net: Decimal
    other_cost_net: Decimal
    vat_rate: Decimal
    commission_rate: Decimal
    target_margin: Decimal
    quantity_sold: int | None = Field(default=None, ge=0, le=9223372036854775807, strict=True)

    @field_validator("selling_price_gross", "purchase_cost_net", "shipping_cost_net", "packaging_cost_net", "other_cost_net", "vat_rate", "commission_rate", "target_margin", mode="before")
    @classmethod
    def reject_floats(cls, value):
        if isinstance(value, (float, bool)):
            raise ValueError("Use a decimal string or integer, not a float or boolean.")
        return value

    @field_validator("product_name", "category")
    @classmethod
    def nonblank(cls, value):
        if not value.strip():
            raise ValueError("Provide a nonempty string.")
        return value.strip()

    def domain(self):
        product = ProductInput(**{field: getattr(self, field) for field in ProductInput.__dataclass_fields__})
        validate_product(product)
        return product


class ProductPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sku: str | None = None
    marketplace: str | None = None
    product_name: str | None = None
    category: str | None = None
    selling_price_gross: str | int | None = None
    purchase_cost_net: str | int | None = None
    shipping_cost_net: str | int | None = None
    packaging_cost_net: str | int | None = None
    other_cost_net: str | int | None = None
    vat_rate: str | int | None = None
    commission_rate: str | int | None = None
    target_margin: str | int | None = None
    quantity_sold: int | None = Field(default=None, ge=0, le=9223372036854775807, strict=True)


class PricingRequest(BaseModel):
    product: ProductData
    target_margin: str | None = None


class BatchRequest(BaseModel):
    product_ids: list[int] = Field(min_length=1, max_length=500)
    target_margin: str | None = None
