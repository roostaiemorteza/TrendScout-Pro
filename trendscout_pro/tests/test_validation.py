import unittest
from dataclasses import replace
from decimal import Decimal

from trendscout_pro.domain.errors import DomainValidationError
from trendscout_pro.domain.models import ProductInput
from trendscout_pro.domain.pricing import calculate_pricing
from trendscout_pro.domain.validation import validate_product


def product(**changes):
    base = ProductInput("000123", "Trendyol", Decimal("1200"), Decimal("500"), Decimal("50"), Decimal("20"), Decimal("10"), Decimal("0.2"), Decimal("0.1"), Decimal("0.3"))
    return replace(base, **changes)


class ValidationTests(unittest.TestCase):
    def test_invalid_values(self):
        cases = [
            ("selling_price_gross", Decimal("0")), ("selling_price_gross", Decimal("-1")),
            ("selling_price_gross", Decimal("1.001")), ("purchase_cost_net", Decimal("-1")),
            ("shipping_cost_net", Decimal("-1")), ("packaging_cost_net", Decimal("-1")),
            ("other_cost_net", Decimal("-1")), ("commission_rate", Decimal("-0.1")),
            ("commission_rate", Decimal("1")), ("vat_rate", Decimal("-0.1")),
            ("vat_rate", Decimal("1.1")), ("target_margin", Decimal("-0.1")),
            ("target_margin", Decimal("1")), ("sku", ""), ("marketplace", "  "),
            ("sku", 123), ("marketplace", None), ("purchase_cost_net", Decimal("NaN")),
            ("purchase_cost_net", Decimal("Infinity")), ("purchase_cost_net", Decimal("-Infinity")),
            ("purchase_cost_net", 1.0), ("purchase_cost_net", True), ("purchase_cost_net", None),
            ("purchase_cost_net", Decimal("1000000000000.01")), ("vat_rate", Decimal("0.1234567")),
        ]
        for field, value in cases:
            with self.subTest(field=field, value=value):
                with self.assertRaises(DomainValidationError) as caught:
                    calculate_pricing(product(**{field: value}))
                self.assertTrue(any(issue.field == field and issue.code and issue.message for issue in caught.exception.issues))

    def test_limits_and_trailing_zeros(self):
        validate_product(product(selling_price_gross=Decimal("1000000000000.000"), purchase_cost_net=Decimal("10.000"), vat_rate=Decimal("1.0000000")))

    def test_identity(self):
        self.assertEqual(product(sku=" 00Ab ", marketplace=" Shop ").identity, ("Shop", "00Ab"))
        self.assertEqual(calculate_pricing(product()).sku, "000123")
