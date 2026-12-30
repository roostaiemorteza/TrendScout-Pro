from decimal import Decimal

from .errors import DomainValidationError, ValidationIssue
from .models import ProductInput

MONEY_FIELDS = ("selling_price_gross", "purchase_cost_net", "shipping_cost_net", "packaging_cost_net", "other_cost_net")
RATE_FIELDS = ("vat_rate", "commission_rate", "target_margin")
MAX_MONEY = Decimal("1000000000000.00")


def _effective_places(value: Decimal) -> int:
    digits = value.as_tuple().digits
    exponent = value.as_tuple().exponent
    if not any(digits):
        return 0
    trailing = 0
    for digit in reversed(digits):
        if digit:
            break
        trailing += 1
    return max(0, -exponent - trailing)


def validate_product(product: ProductInput) -> None:
    if not isinstance(product, ProductInput):
        raise DomainValidationError((ValidationIssue("product", "type", "Provide a ProductInput instance."),))
    issues = []
    for field in ("sku", "marketplace"):
        value = getattr(product, field)
        if not isinstance(value, str) or not value.strip():
            issues.append(ValidationIssue(field, "identifier", "Provide a nonempty string."))
    for field in MONEY_FIELDS + RATE_FIELDS:
        value = getattr(product, field)
        if not isinstance(value, Decimal):
            issues.append(ValidationIssue(field, "type", "Provide a finite Decimal value; floats and booleans are not accepted."))
            continue
        if not value.is_finite():
            issues.append(ValidationIssue(field, "finite", "Provide a finite Decimal value."))
            continue
        if field in MONEY_FIELDS:
            if value < (Decimal("0.01") if field == "selling_price_gross" else Decimal(0)) or value > MAX_MONEY:
                issues.append(ValidationIssue(field, "range", "Use a permitted nonnegative amount within the monetary limit; selling price must be at least 0.01."))
            if _effective_places(value) > 2:
                issues.append(ValidationIssue(field, "precision", "Use whole kurus, with at most two effective decimal places."))
        else:
            if value < 0 or (value > 1 if field == "vat_rate" else value >= 1):
                issues.append(ValidationIssue(field, "range", "Use a decimal fraction in the permitted range."))
            if _effective_places(value) > 6:
                issues.append(ValidationIssue(field, "precision", "Use at most six effective decimal places."))
    if issues:
        raise DomainValidationError(tuple(issues))
