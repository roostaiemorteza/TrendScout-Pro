from dataclasses import dataclass
from decimal import Decimal
from enum import Enum


class ProfitabilityStatus(str, Enum):
    PROFIT = "PROFIT"
    BREAK_EVEN = "BREAK_EVEN"
    LOSS = "LOSS"


class RecommendationStatus(str, Enum):
    AVAILABLE = "AVAILABLE"
    TARGET_UNREACHABLE = "TARGET_UNREACHABLE"
    NO_POSITIVE_BREAK_EVEN = "NO_POSITIVE_BREAK_EVEN"


@dataclass(frozen=True)
class ProductInput:
    sku: str
    marketplace: str
    selling_price_gross: Decimal
    purchase_cost_net: Decimal
    shipping_cost_net: Decimal
    packaging_cost_net: Decimal
    other_cost_net: Decimal
    vat_rate: Decimal
    commission_rate: Decimal
    target_margin: Decimal

    @property
    def identity(self) -> tuple[str, str]:
        return (self.marketplace.strip(), self.sku.strip())


@dataclass(frozen=True)
class PricingResult:
    sku: str
    marketplace: str
    net_revenue: Decimal
    vat_amount: Decimal
    commission_amount: Decimal
    total_fixed_unit_cost: Decimal
    contribution_profit: Decimal
    contribution_margin: Decimal
    break_even_price_gross: Decimal | None
    suggested_price_gross: Decimal | None
    projected_contribution_margin: Decimal | None
    profitability_status: ProfitabilityStatus
    recommendation_status: RecommendationStatus
    recommendation_reason: str
