import json
from decimal import Decimal, DecimalException, ROUND_HALF_UP, localcontext

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from .database import PricingScenario
from .products import find_product, pricing_response, to_data
from trendscout_pro.domain.validation import _effective_places


class ScenarioOptions(BaseModel):
    model_config = ConfigDict(extra="forbid")
    product_ids: list[int] = Field(min_length=1, max_length=500)
    target_margin: str | None = None
    commission_rate: str | None = None
    shipping_cost: str | None = None
    shipping_increase: str | None = None
    packaging_cost: str | None = None
    other_cost: str | None = None
    discount_rate: str | None = None

    @model_validator(mode="after")
    def validate_options(self):
        if len(self.product_ids) != len(set(self.product_ids)):
            raise ValueError("Product IDs must be unique.")
        if self.shipping_cost is not None and self.shipping_increase is not None:
            raise ValueError("Use shipping_cost or shipping_increase, not both.")
        for field in ("target_margin", "commission_rate", "discount_rate"):
            value = getattr(self, field)
            if value is not None:
                try:
                    number = Decimal(value)
                    if not number.is_finite() or not Decimal(0) <= number < Decimal(1) or _effective_places(number) > 6:
                        raise ValueError
                except (DecimalException, ValueError) as exc:
                    raise ValueError(f"{field} must be a fraction in [0, 1) with at most six decimal places.") from exc
        for field in ("shipping_cost", "shipping_increase", "packaging_cost", "other_cost"):
            value = getattr(self, field)
            if value is not None:
                try:
                    number = Decimal(value)
                    if not number.is_finite() or number < 0 or number > Decimal("1000000000000") or number != number.quantize(Decimal("0.01")):
                        raise ValueError
                except (DecimalException, ValueError) as exc:
                    raise ValueError(f"{field} must be a nonnegative whole-kurus amount.") from exc
        return self


class NamedScenario(ScenarioOptions):
    name: str = Field(min_length=1, max_length=200)


def compare(options, session):
    rows = [(product_id, to_data(*find_product(session, product_id))) for product_id in options.product_ids]
    weighted = all(data.quantity_sold is not None for _product_id, data in rows)
    baseline_total = Decimal(0)
    scenario_total = Decimal(0)
    baseline_revenue = Decimal(0)
    scenario_revenue = Decimal(0)
    comparisons = []
    with localcontext() as context:
        context.prec = 80
        for product_id, data in rows:
            changes = {}
            if options.target_margin is not None:
                changes["target_margin"] = Decimal(options.target_margin)
            if options.commission_rate is not None:
                changes["commission_rate"] = Decimal(options.commission_rate)
            if options.shipping_cost is not None:
                changes["shipping_cost_net"] = Decimal(options.shipping_cost)
            if options.shipping_increase is not None:
                changes["shipping_cost_net"] = data.shipping_cost_net + Decimal(options.shipping_increase)
            if options.packaging_cost is not None:
                changes["packaging_cost_net"] = Decimal(options.packaging_cost)
            if options.other_cost is not None:
                changes["other_cost_net"] = Decimal(options.other_cost)
            if options.discount_rate is not None:
                changes["selling_price_gross"] = (data.selling_price_gross * (1 - Decimal(options.discount_rate))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            changed = data.model_copy(update=changes)
            baseline = pricing_response(data)
            scenario = pricing_response(changed)
            quantity = data.quantity_sold if weighted else 1
            baseline_total += Decimal(baseline["contribution_profit"]) * quantity
            scenario_total += Decimal(scenario["contribution_profit"]) * quantity
            baseline_revenue += Decimal(baseline["net_revenue"]) * quantity
            scenario_revenue += Decimal(scenario["net_revenue"]) * quantity
            comparisons.append({"product_id": product_id, "input": data.model_dump(mode="json"), "scenario_input": changed.model_dump(mode="json"), "baseline": baseline, "scenario": scenario})
        before_margin = baseline_total / baseline_revenue if baseline_revenue else None
        after_margin = scenario_total / scenario_revenue if scenario_revenue else None
        return {"product_count": len(rows), "aggregation_basis": "quantity_weighted" if weighted else "one_unit_per_product_simulation", "baseline_contribution_profit": str(baseline_total), "scenario_contribution_profit": str(scenario_total), "contribution_profit_difference": str(scenario_total - baseline_total), "margin_difference": str(after_margin - before_margin) if before_margin is not None and after_margin is not None else None, "products_becoming_loss_making": sum(item["baseline"]["profitability_status"] != "LOSS" and item["scenario"]["profitability_status"] == "LOSS" for item in comparisons), "products_returning_to_profit": sum(item["baseline"]["profitability_status"] == "LOSS" and item["scenario"]["profitability_status"] == "PROFIT" for item in comparisons), "unreachable_target_count": sum(item["scenario"]["recommendation_status"] != "AVAILABLE" for item in comparisons), "products": comparisons}


def router_for(get_session):
    router = APIRouter(prefix="/api/v1/scenarios", tags=["Scenarios"])

    @router.post("/compare")
    def compare_scenario(options: ScenarioOptions, session: Session = Depends(get_session)):
        return compare(options, session)

    @router.post("", status_code=201)
    def save_scenario(options: NamedScenario, session: Session = Depends(get_session)):
        result = compare(options, session)
        snapshot = {"assumptions": options.model_dump(), "result": result}
        record = PricingScenario(name=options.name.strip(), snapshot=json.dumps(snapshot, ensure_ascii=False))
        if not record.name:
            raise HTTPException(422, "Scenario name must not be blank.")
        session.add(record)
        session.commit()
        return {"id": record.id, "name": record.name, **snapshot}

    @router.get("")
    def list_scenarios(session: Session = Depends(get_session)):
        records = session.scalars(select(PricingScenario).order_by(PricingScenario.id.desc()).limit(100)).all()
        return {"items": [{"id": record.id, "name": record.name, "created_at": record.created_at.isoformat()} for record in records]}

    @router.get("/{scenario_id}")
    def get_scenario(scenario_id: int, session: Session = Depends(get_session)):
        record = session.get(PricingScenario, scenario_id)
        if record is None:
            raise HTTPException(404, "Scenario not found.")
        return {"id": record.id, "name": record.name, **json.loads(record.snapshot)}

    @router.patch("/{scenario_id}")
    def update_scenario(scenario_id: int, options: NamedScenario, session: Session = Depends(get_session)):
        record = session.get(PricingScenario, scenario_id)
        if record is None:
            raise HTTPException(404, "Scenario not found.")
        name = options.name.strip()
        if not name:
            raise HTTPException(422, "Scenario name must not be blank.")
        snapshot = {"assumptions": options.model_dump(), "result": compare(options, session)}
        record.name = name
        record.snapshot = json.dumps(snapshot, ensure_ascii=False)
        session.commit()
        return {"id": record.id, "name": record.name, **snapshot}

    @router.delete("/{scenario_id}", status_code=204)
    def delete_scenario(scenario_id: int, session: Session = Depends(get_session)):
        record = session.get(PricingScenario, scenario_id)
        if record is None:
            raise HTTPException(404, "Scenario not found.")
        session.delete(record)
        session.commit()

    return router
