import csv
import io
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from sqlalchemy.orm import Session

from trendscout_pro.backend.app.database import AppSettings, Base, make_engine
from trendscout_pro.backend.app.main import create_app
from trendscout_pro.backend.app.reports import literal


@pytest.fixture
def client():
    engine = make_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with TestClient(create_app(engine)) as instance:
        yield instance
    engine.dispose()


def test_settings_and_sample_loading(client):
    assert client.get("/api/v1/settings").json()["currency"] == "TRY"
    assert client.get("/api/v1/settings").json()["language"] == "tr"
    assert client.get("/api/v1/settings").json()["number_format"] == "tr"
    assert client.patch("/api/v1/settings", json={"language": "tr", "default_vat_rate": "0.18"}).status_code == 200
    assert client.get("/api/v1/settings").json()["language"] == "tr"
    assert client.patch("/api/v1/settings", json={"default_target_margin": "1"}).status_code == 422
    loaded = client.post("/api/v1/samples/load", json={}).json()
    assert loaded["inserted"] == 70
    assert client.post("/api/v1/samples/load", json={}).status_code == 409
    repeated = client.post("/api/v1/samples/load", json={"confirm_mix": True}).json()
    assert repeated["inserted"] == 0 and repeated["skipped"] == 70
    dashboard = client.get("/api/v1/dashboard").json()
    assert dashboard["product_count"] == 70
    assert dashboard["sales_metrics"] is not None
    assert Decimal(dashboard["sales_metrics"]["gross_sales_value"]) > 0


def test_new_defaults_and_legacy_settings_are_compatible(client):
    with Session(client.app.state.engine) as session:
        session.add(AppSettings(id=1, payload='{"language":"en","number_format":"en"}'))
        session.commit()
    settings = client.get("/api/v1/settings").json()
    assert settings["language"] == "en"
    assert settings["default_commission_rate"] == "0.00"
    assert settings["default_packaging_cost"] == "0.00"
    assert client.patch("/api/v1/settings", json={"default_commission_rate": "0.125", "default_packaging_cost": "12.35"}).status_code == 200
    persisted = client.get("/api/v1/settings").json()
    assert persisted["default_commission_rate"] == "0.125"
    assert persisted["default_packaging_cost"] == "12.35"
    for update in ({"default_commission_rate": "1"}, {"default_commission_rate": "NaN"}, {"default_packaging_cost": "-1"}, {"default_packaging_cost": "0.001"}):
        assert client.patch("/api/v1/settings", json=update).status_code == 422


def test_csv_injection_and_missing_quantity(client):
    payload = {"sku": "=1+1", "marketplace": "Store", "product_name": "+formula", "category": "Home", "selling_price_gross": "1200", "purchase_cost_net": "500", "shipping_cost_net": "50", "packaging_cost_net": "20", "other_cost_net": "10", "vat_rate": "0.2", "commission_rate": "0.1", "target_margin": "0.3"}
    assert client.post("/api/v1/products", json=payload).status_code == 201
    exported = client.get("/api/v1/reports/products.csv")
    row = next(csv.DictReader(io.StringIO(exported.content.decode("utf-8-sig"))))
    assert row["sku"] == "'=1+1"
    assert row["product_name"] == "'+formula"
    assert client.get("/api/v1/dashboard").json()["sales_metrics"] is None
    assert literal("\tformula") == "'\tformula"
    assert literal(" =1+1") == "' =1+1"


def test_quantity_weighted_dashboard(client):
    payload = {"sku": "A", "marketplace": "Store", "product_name": "Example", "category": "Home", "selling_price_gross": "1200", "purchase_cost_net": "500", "shipping_cost_net": "50", "packaging_cost_net": "20", "other_cost_net": "10", "vat_rate": "0.2", "commission_rate": "0.1", "target_margin": "0.3", "quantity_sold": 3}
    assert client.post("/api/v1/products", json=payload).status_code == 201
    result = client.get("/api/v1/dashboard").json()
    assert Decimal(result["sales_metrics"]["contribution_profit"]) == Decimal("900")
    assert Decimal(result["sales_metrics"]["overall_contribution_margin"]) == Decimal("0.3")


def test_excel_report_structure(client):
    openpyxl = pytest.importorskip("openpyxl")
    payload = {"sku": "000123", "marketplace": "Store", "product_name": "=Example", "category": "Home", "selling_price_gross": "1200", "purchase_cost_net": "500", "shipping_cost_net": "50", "packaging_cost_net": "20", "other_cost_net": "10", "vat_rate": "0.2", "commission_rate": "0.1", "target_margin": "0.3"}
    client.post("/api/v1/products", json=payload)
    result = client.get("/api/v1/reports/analysis.xlsx")
    workbook = openpyxl.load_workbook(io.BytesIO(result.content), data_only=False)
    assert workbook.sheetnames == ["Executive Summary", "Product Analysis", "Pricing Recommendations", "Loss Making Products", "Data Quality", "Assumptions"]
    assert workbook["Product Analysis"]["A2"].value == "000123"
    assert workbook["Product Analysis"]["B2"].value == "'=Example"
    assert workbook["Product Analysis"]["G2"].value == 300


def test_sample_workbook_uses_numeric_values_for_locale_independent_import(client):
    openpyxl = pytest.importorskip("openpyxl")
    pytest.importorskip("defusedxml")
    response = client.get("/api/v1/samples/products.xlsx")
    assert response.status_code == 200
    workbook = openpyxl.load_workbook(io.BytesIO(response.content))
    assert workbook.active["A2"].data_type == "s"
    assert workbook.active["E2"].data_type == "n"
    preview = client.post("/api/v1/imports/preview", files={"file": ("sample.xlsx", response.content)}, data={"number_format": "tr"})
    assert preview.status_code == 200
    assert preview.json()["valid_rows"] == 70
