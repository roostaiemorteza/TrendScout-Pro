import csv
from collections import Counter

from trendscout_pro.backend.app.database import ROOT
from trendscout_pro.backend.app.products import pricing_response
from trendscout_pro.backend.app.schemas import ProductData


def test_portfolio_catalogue_uses_valid_synthetic_products_and_financial_cases():
    with (ROOT / "samples" / "portfolio_products.csv").open(encoding="utf-8-sig", newline="") as source:
        rows = list(csv.DictReader(source))
    assert len(rows) == 56
    assert len({row["sku"] for row in rows}) == len(rows)
    assert all(row["sku"].startswith("DEMO-") for row in rows)
    assert len({row["product_name"] for row in rows}) == len(rows)
    for field in ("marketplace", "selling_price_gross", "commission_rate", "shipping_cost_net", "quantity_sold"):
        assert len({row[field] for row in rows}) >= 3
    for row in rows:
        row["quantity_sold"] = int(row["quantity_sold"])
    results = [pricing_response(ProductData.model_validate(row)) for row in rows]
    assert {"PROFIT", "LOSS", "BREAK_EVEN"} <= set(Counter(r["profitability_status"] for r in results))
    assert any(r["recommendation_status"] == "TARGET_UNREACHABLE" for r in results)
    assert any(r["profitability_status"] == "LOSS" and r["recommendation_status"] == "AVAILABLE" for r in results)
