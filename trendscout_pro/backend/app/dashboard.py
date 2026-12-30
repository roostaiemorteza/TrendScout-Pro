from collections import Counter
from decimal import Decimal, localcontext
from statistics import median

from sqlalchemy import select

from .database import ImportBatch
from .products import pricing_response, to_data


def summarize(rows, session):
    with localcontext() as context:
        context.prec = 80
        items = []
        for product, marketplace in rows:
            data = to_data(product, marketplace)
            result = pricing_response(data)
            items.append({"id": product.id, "sku": data.sku, "product_name": data.product_name, "marketplace": data.marketplace, "category": data.category, "data": data, "result": result})
        counts = Counter(item["result"]["profitability_status"] for item in items)
        margins = [Decimal(item["result"]["contribution_margin"]) for item in items]
        distribution = {"negative": 0, "zero_to_10_percent": 0, "10_to_30_percent": 0, "30_percent_or_more": 0}
        for margin in margins:
            key = "negative" if margin < 0 else "zero_to_10_percent" if margin < Decimal("0.1") else "10_to_30_percent" if margin < Decimal("0.3") else "30_percent_or_more"
            distribution[key] += 1
        coverage = sum(item["data"].quantity_sold is not None for item in items)
        sales = None
        if items and coverage == len(items):
            totals = {key: Decimal(0) for key in ("gross_sales_value", "net_revenue", "commission_cost", "shipping_cost", "contribution_profit")}
            for item in items:
                data, result = item["data"], item["result"]
                quantity = data.quantity_sold
                totals["gross_sales_value"] += data.selling_price_gross * quantity
                totals["net_revenue"] += Decimal(result["net_revenue"]) * quantity
                totals["commission_cost"] += Decimal(result["commission_amount"]) * quantity
                totals["shipping_cost"] += data.shipping_cost_net * quantity
                totals["contribution_profit"] += Decimal(result["contribution_profit"]) * quantity
            sales = {key: str(value) for key, value in totals.items()}
            sales["overall_contribution_margin"] = str(totals["contribution_profit"] / totals["net_revenue"]) if totals["net_revenue"] else None
        def summary(item):
            return {key: item[key] for key in ("id", "sku", "product_name", "marketplace", "category")} | {"contribution_profit": item["result"]["contribution_profit"], "contribution_margin": item["result"]["contribution_margin"]}
        losses = sorted((item for item in items if item["result"]["profitability_status"] == "LOSS"), key=lambda item: Decimal(item["result"]["contribution_profit"]))
        highest = sorted(items, key=lambda item: Decimal(item["result"]["contribution_margin"]), reverse=True)
        batches = session.scalars(select(ImportBatch).order_by(ImportBatch.created_at.desc()).limit(10)).all()
        return {"product_count": len(items), "profitable_product_count": counts["PROFIT"], "loss_making_product_count": counts["LOSS"], "break_even_product_count": counts["BREAK_EVEN"], "unreachable_recommendation_count": sum(item["result"]["recommendation_status"] != "AVAILABLE" for item in items), "products_requiring_review": sum(item["result"]["profitability_status"] != "PROFIT" or item["result"]["recommendation_status"] != "AVAILABLE" for item in items), "median_contribution_margin": str(median(margins)) if margins else None, "marketplace_breakdown": dict(Counter(item["marketplace"] for item in items)), "category_breakdown": dict(Counter(item["category"] for item in items)), "margin_distribution": distribution, "top_loss_making_products": [summary(item) for item in losses[:10]], "highest_margin_products": [summary(item) for item in highest[:10]], "recent_imports": [{"batch_id": batch.id, "filename": batch.filename, "status": batch.status, "created_at": batch.created_at.isoformat()} for batch in batches], "sales_metrics": sales, "quantity_coverage": {"supplied": coverage, "total": len(items)}}
