from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP, localcontext
from fractions import Fraction

from .models import PricingResult, ProductInput, ProfitabilityStatus, RecommendationStatus
from .validation import validate_product


def round_money(value: Decimal) -> Decimal:
    """Round a finite monetary value for display, not price recommendations."""
    with localcontext() as context:
        context.prec = max(34, len(value.as_tuple().digits) + abs(value.as_tuple().exponent) + 3)
        return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _decimal(value: Fraction) -> Decimal:
    return Decimal(value.numerator) / Decimal(value.denominator)


def _minimum_price(numerator: Fraction, denominator: Fraction) -> Decimal | None:
    if denominator < 0 or (denominator == 0 and numerator > 0):
        return None
    if numerator == 0:
        return Decimal("0.01")
    cents = numerator * 100 / denominator
    whole_cents = max(1, -(-cents.numerator // cents.denominator))
    return Decimal(whole_cents).scaleb(-2)


def calculate_pricing(product: ProductInput) -> PricingResult:
    validate_product(product)
    with localcontext() as context:
        context.prec = 80
        price = Fraction(product.selling_price_gross)
        vat = Fraction(product.vat_rate)
        commission_rate = Fraction(product.commission_rate)
        target = Fraction(product.target_margin)
        fixed = sum((Fraction(getattr(product, field)) for field in ("purchase_cost_net", "shipping_cost_net", "packaging_cost_net", "other_cost_net")), Fraction(0))
        revenue = price / (1 + vat)
        commission = price * commission_rate
        profit = revenue - commission - fixed
        break_denominator = 1 - commission_rate * (1 + vat)
        target_denominator = break_denominator - target
        numerator = fixed * (1 + vat)
        break_even = _minimum_price(numerator, break_denominator)
        suggestion = _minimum_price(numerator, target_denominator) if break_even is not None else None
        if break_even is None:
            status = RecommendationStatus.NO_POSITIVE_BREAK_EVEN
            reason = "No positive price can achieve a non-loss result."
        elif suggestion is None:
            status = RecommendationStatus.TARGET_UNREACHABLE
            reason = "The requested target margin cannot be achieved at a positive price."
        else:
            status = RecommendationStatus.AVAILABLE
            reason = "The minimum permitted target-achieving price is available."
        projected = None
        if suggestion is not None:
            projected_fraction = 1 - commission_rate * (1 + vat) - numerator / Fraction(suggestion)
            with localcontext() as projected_context:
                projected_context.rounding = ROUND_CEILING
                projected = _decimal(projected_fraction)
        profitability = ProfitabilityStatus.PROFIT if profit > 0 else ProfitabilityStatus.LOSS if profit < 0 else ProfitabilityStatus.BREAK_EVEN
        return PricingResult(product.sku, product.marketplace, _decimal(revenue), _decimal(price - revenue), _decimal(commission), _decimal(fixed), _decimal(profit), _decimal(profit / revenue), break_even, suggestion, projected, profitability, status, reason)
