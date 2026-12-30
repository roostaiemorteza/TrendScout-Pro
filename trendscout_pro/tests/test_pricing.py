import unittest
from dataclasses import FrozenInstanceError, replace
from decimal import Decimal, getcontext
from fractions import Fraction

from trendscout_pro.domain.models import ProfitabilityStatus, RecommendationStatus
from trendscout_pro.domain.pricing import calculate_pricing, round_money
from trendscout_pro.tests.test_validation import product

D = Decimal


class PricingTests(unittest.TestCase):
    def test_reference_a(self):
        result = calculate_pricing(product())
        self.assertEqual((result.net_revenue, result.vat_amount, result.commission_amount, result.total_fixed_unit_cost, result.contribution_profit, result.contribution_margin), tuple(map(D, ("1000", "200", "120", "580", "300", "0.30"))))
        self.assertEqual((result.break_even_price_gross, result.suggested_price_gross, result.projected_contribution_margin), (D("790.91"), D("1200.00"), D("0.30")))
        self.assertEqual((result.profitability_status, result.recommendation_status), (ProfitabilityStatus.PROFIT, RecommendationStatus.AVAILABLE))

    def test_reference_b(self):
        result = calculate_pricing(product(selling_price_gross=D("600")))
        self.assertEqual((result.net_revenue, result.vat_amount, result.commission_amount, result.contribution_profit, result.contribution_margin), tuple(map(D, ("500", "100", "60", "-140", "-0.28"))))
        self.assertEqual((result.break_even_price_gross, result.suggested_price_gross, result.profitability_status), (D("790.91"), D("1200"), ProfitabilityStatus.LOSS))

    def test_reference_c(self):
        result = calculate_pricing(product(selling_price_gross=D("100"), purchase_cost_net=D("90"), shipping_cost_net=D(0), packaging_cost_net=D(0), other_cost_net=D(0), vat_rate=D(0), target_margin=D(0)))
        self.assertEqual((result.contribution_profit, result.contribution_margin, result.break_even_price_gross, result.suggested_price_gross, result.profitability_status), (D(0), D(0), D("100"), D("100"), ProfitabilityStatus.BREAK_EVEN))

    def test_reference_d(self):
        result = calculate_pricing(product(selling_price_gross=D("200"), purchase_cost_net=D("100"), shipping_cost_net=D(0), packaging_cost_net=D(0), other_cost_net=D(0), target_margin=D("0.2")))
        self.assertEqual((result.break_even_price_gross, result.suggested_price_gross), (D("136.37"), D("176.48")))
        self.assertGreaterEqual(result.projected_contribution_margin, D("0.2"))
        self.assertLess(Fraction(D("176.47")) * Fraction(D("0.68")), Fraction(120))

    def test_reference_e_f_g(self):
        base = product(selling_price_gross=D("1000"), purchase_cost_net=D("100"), shipping_cost_net=D(0), packaging_cost_net=D(0), other_cost_net=D(0))
        unreachable = calculate_pricing(replace(base, commission_rate=D("0.5"), target_margin=D("0.5")))
        self.assertEqual((unreachable.break_even_price_gross, unreachable.suggested_price_gross, unreachable.projected_contribution_margin, unreachable.recommendation_status), (D("300"), None, None, RecommendationStatus.TARGET_UNREACHABLE))
        impossible = calculate_pricing(replace(base, commission_rate=D("0.9"), target_margin=D("0.1")))
        self.assertEqual((impossible.break_even_price_gross, impossible.suggested_price_gross, impossible.projected_contribution_margin, impossible.recommendation_status), (None, None, None, RecommendationStatus.NO_POSITIVE_BREAK_EVEN))
        zero = calculate_pricing(replace(base, selling_price_gross=D("100"), purchase_cost_net=D(0), vat_rate=D(0), commission_rate=D(0)))
        self.assertEqual((zero.contribution_profit, zero.contribution_margin, zero.break_even_price_gross, zero.suggested_price_gross), (D(100), D(1), D("0.01"), D("0.01")))

    def test_zero_denominators_and_zero_costs(self):
        base = product(purchase_cost_net=D(0), shipping_cost_net=D(0), packaging_cost_net=D(0), other_cost_net=D(0), vat_rate=D(0), commission_rate=D("0.5"), target_margin=D("0.5"))
        self.assertEqual(calculate_pricing(base).suggested_price_gross, D("0.01"))
        self.assertEqual(calculate_pricing(replace(base, target_margin=D("0.6"))).recommendation_status, RecommendationStatus.TARGET_UNREACHABLE)
        self.assertEqual(calculate_pricing(replace(base, purchase_cost_net=D(1))).recommendation_status, RecommendationStatus.TARGET_UNREACHABLE)
        zero_break = replace(base, vat_rate=D(1), target_margin=D(0))
        self.assertEqual(calculate_pricing(zero_break).break_even_price_gross, D("0.01"))
        self.assertEqual(calculate_pricing(replace(zero_break, purchase_cost_net=D(1))).recommendation_status, RecommendationStatus.NO_POSITIVE_BREAK_EVEN)
        self.assertEqual(calculate_pricing(replace(zero_break, commission_rate=D("0.6"))).recommendation_status, RecommendationStatus.NO_POSITIVE_BREAK_EVEN)

    def test_context_immutability_and_small_values(self):
        item = product(selling_price_gross=D("0.01"), purchase_cost_net=D("0.01"), shipping_cost_net=D(0), packaging_cost_net=D(0), other_cost_net=D(0), vat_rate=D(0), commission_rate=D(0), target_margin=D(0))
        original = getcontext().copy()
        first = calculate_pricing(item)
        self.assertEqual(first, calculate_pricing(item))
        self.assertEqual(str(original), str(getcontext()))
        self.assertEqual(item.selling_price_gross, D("0.01"))
        with self.assertRaises(FrozenInstanceError):
            item.sku = "changed"
        self.assertEqual(first.suggested_price_gross, D("0.01"))
        self.assertEqual(round_money(D("1.005")), D("1.01"))

    def test_profit_sign_before_display_rounding(self):
        result = calculate_pricing(product(selling_price_gross=D("0.01"), purchase_cost_net=D(0), shipping_cost_net=D(0), packaging_cost_net=D(0), other_cost_net=D(0), vat_rate=D(1), commission_rate=D("0.499999"), target_margin=D(0)))
        self.assertEqual(round_money(result.contribution_profit), D("0.00"))
        self.assertEqual(result.profitability_status, ProfitabilityStatus.PROFIT)

    def test_exact_price_matrix(self):
        for cost in (D(0), D("0.01"), D("100"), D("1000000000000")):
            for vat in (D(0), D("0.2"), D(1)):
                for commission in (D(0), D("0.1"), D("0.5"), D("0.9")):
                    previous = None
                    for target in (D(0), D("0.2"), D("0.5"), D("0.9")):
                        item = product(purchase_cost_net=cost, shipping_cost_net=D(0), packaging_cost_net=D(0), other_cost_net=D(0), vat_rate=vat, commission_rate=commission, target_margin=target)
                        result = calculate_pricing(item)
                        self.assertTrue(result.recommendation_reason)
                        if result.suggested_price_gross is None:
                            continue
                        price = result.suggested_price_gross
                        denominator = 1 - Fraction(target) - Fraction(commission) * (1 + Fraction(vat))
                        required = Fraction(cost) * (1 + Fraction(vat))
                        self.assertGreaterEqual(price, D("0.01"))
                        self.assertEqual(Fraction(price) * 100 % 1, 0)
                        self.assertGreaterEqual(Fraction(price) * denominator, required)
                        if price > D("0.01"):
                            self.assertLess((Fraction(price) - Fraction(1, 100)) * denominator, required)
                        self.assertGreaterEqual(result.projected_contribution_margin, target)
                        if previous is not None:
                            self.assertGreaterEqual(price, previous)
                        previous = price

    def test_current_price_can_exceed_suggestion(self):
        result = calculate_pricing(product(selling_price_gross=D("2000")))
        self.assertEqual(result.suggested_price_gross, D("1200"))
