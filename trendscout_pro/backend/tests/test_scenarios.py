from fastapi.testclient import TestClient
from trendscout_pro.backend.app.database import Base, make_engine
from trendscout_pro.backend.app.main import create_app


def test_scenario_comparison_and_snapshot():
    engine = make_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    payload = {"sku": "000123", "marketplace": "Trendyol", "product_name": "Example", "category": "Home", "selling_price_gross": "1200", "purchase_cost_net": "500", "shipping_cost_net": "50", "packaging_cost_net": "20", "other_cost_net": "10", "vat_rate": "0.20", "commission_rate": "0.10", "target_margin": "0.30"}
    with TestClient(create_app(engine)) as client:
        product_id = client.post("/api/v1/products", json=payload).json()["id"]
        options = {"product_ids": [product_id], "shipping_increase": "50", "commission_rate": "0.20", "discount_rate": "0.10", "target_margin": "0.25"}
        result = client.post("/api/v1/scenarios/compare", json=options)
        assert result.status_code == 200
        assert result.json()["aggregation_basis"] == "one_unit_per_product_simulation"
        assert result.json()["baseline_contribution_profit"] == "300"
        assert result.json()["scenario_contribution_profit"] == "54"
        saved = client.post("/api/v1/scenarios", json={"name": "Example", **options}).json()
        assert client.patch(f"/api/v1/products/{product_id}", json={"purchase_cost_net": "100"}).status_code == 200
        loaded = client.get(f"/api/v1/scenarios/{saved['id']}").json()
        assert loaded["result"] == saved["result"]
        edited = client.patch(f"/api/v1/scenarios/{saved['id']}", json={"name": "Revised", **options, "shipping_increase": "20"})
        assert edited.status_code == 200
        assert edited.json()["name"] == "Revised"
        assert client.get(f"/api/v1/scenarios/{saved['id']}").json()["assumptions"]["shipping_increase"] == "20"
        assert client.patch("/api/v1/scenarios/9999", json={"name": "Missing", **options}).status_code == 404
        cost_scenario = client.post("/api/v1/scenarios/compare", json={"product_ids": [product_id], "packaging_cost": "30.25", "other_cost": "15.50"})
        assert cost_scenario.status_code == 200
        compared = cost_scenario.json()["products"][0]
        assert compared["scenario_input"]["packaging_cost_net"] == "30.25"
        assert compared["scenario_input"]["other_cost_net"] == "15.50"
        assert client.get(f"/api/v1/products/{product_id}").json()["packaging_cost_net"] == "20"
        for invalid in ("-1", "0.001", "NaN", "1000000000000.01"):
            assert client.post("/api/v1/scenarios/compare", json={"product_ids": [product_id], "packaging_cost": invalid}).status_code == 422
        assert client.get(f"/api/v1/products/{product_id}").json()["shipping_cost_net"] == "50"
        assert client.post("/api/v1/scenarios/compare", json={"product_ids": [product_id], "shipping_cost": "2", "shipping_increase": "1"}).status_code == 422
    engine.dispose()
