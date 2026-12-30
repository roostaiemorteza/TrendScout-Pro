import csv
import io
from decimal import Decimal
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from trendscout_pro.backend.app.database import Base, make_engine
from trendscout_pro.backend.app.main import create_app


def test_import_pricing_scenario_and_export_workflow():
    engine = make_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    content = (
        "sku,product_name,marketplace,category,selling_price_gross,purchase_cost_net,"
        "shipping_cost_net,packaging_cost_net,other_cost_net,vat_rate,commission_rate,target_margin\n"
        "0007,Sample,Market,Home,100,100,10,0,0,0.2,0.1,0.2\n"
    ).encode("utf-8")
    try:
        with TestClient(create_app(engine)) as client:
            response = client.post(
                "/api/v1/imports/preview",
                files={"file": ("products.csv", content, "text/csv")},
                data={"number_format": "en"},
            )
            assert response.status_code == 200
            preview = response.json()
            assert preview["valid_rows"] == 1
            assert client.get("/api/v1/products").json()["total"] == 0
            confirmation = client.post(
                f"/api/v1/imports/{preview['batch_id']}/confirm",
                json={"policy": "INSERT_ONLY"},
            )
            assert confirmation.status_code == 200
            assert confirmation.json()["inserted"] == 1
            dashboard = client.get("/api/v1/dashboard").json()
            assert dashboard["loss_making_product_count"] == 1
            products = client.get("/api/v1/products", params={"profitability_status": "LOSS"}).json()
            product_id = products["items"][0]["id"]
            result = client.post(
                "/api/v1/pricing/batch",
                json={"product_ids": [product_id], "target_margin": "0.20"},
            )
            assert result.status_code == 200
            pricing = result.json()["items"][0]["pricing"]
            assert Decimal(pricing["projected_contribution_margin"]) >= Decimal("0.20")
            scenario = client.post(
                "/api/v1/scenarios",
                json={"name": "Higher shipping", "product_ids": [product_id], "shipping_increase": "5"},
            )
            assert scenario.status_code == 201
            assert client.get(f"/api/v1/scenarios/{scenario.json()['id']}").status_code == 200
            assert client.get("/api/v1/reports/scenarios/9999.xlsx").status_code == 404
            with patch("trendscout_pro.backend.app.reports.scenario_workbook_bytes", side_effect=ImportError):
                assert client.get(f"/api/v1/reports/scenarios/{scenario.json()['id']}.xlsx").status_code == 503
            exported = client.get("/api/v1/reports/products.csv")
            assert exported.status_code == 200
            row = next(csv.DictReader(io.StringIO(exported.content.decode("utf-8-sig"))))
            assert row["sku"] == "0007"
            assert Decimal(row["shipping_cost_net"]) == Decimal("10")
    finally:
        engine.dispose()


def test_scenario_report_uses_saved_snapshot():
    openpyxl = pytest.importorskip("openpyxl")
    engine = make_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    product = {"sku": "0007", "product_name": "=Sample", "marketplace": "Market", "category": "Home", "selling_price_gross": "100", "purchase_cost_net": "50", "shipping_cost_net": "10", "packaging_cost_net": "0", "other_cost_net": "0", "vat_rate": "0.2", "commission_rate": "0.1", "target_margin": "0.2"}
    try:
        with TestClient(create_app(engine)) as client:
            product_id = client.post("/api/v1/products", json=product).json()["id"]
            saved = client.post("/api/v1/scenarios", json={"name": "=Scenario", "product_ids": [product_id], "shipping_increase": "5"}).json()
            client.patch(f"/api/v1/products/{product_id}", json={"purchase_cost_net": "20"})
            response = client.get(f"/api/v1/reports/scenarios/{saved['id']}.xlsx")
            assert response.status_code == 200
            workbook = openpyxl.load_workbook(io.BytesIO(response.content), data_only=False)
            sheet = workbook["Scenario Comparison"]
            assert sheet["B1"].value == "'=Scenario"
            assert sheet["A7"].value == "0007"
            assert sheet["B7"].value == "'=Sample"
            actual = Decimal(str(sheet["D7"].value))
            expected = Decimal(saved["result"]["products"][0]["scenario"]["contribution_profit"])
            assert abs(actual - expected) < Decimal("0.000000001")
    finally:
        engine.dispose()
