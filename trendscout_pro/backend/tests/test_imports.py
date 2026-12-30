import io
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from trendscout_pro.backend.app.database import Base, ImportBatch, make_engine
from trendscout_pro.backend.app.imports import parse_number
from trendscout_pro.backend.app.main import create_app
from sqlalchemy.orm import Session


@pytest.fixture
def client():
    engine = make_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with TestClient(create_app(engine)) as instance:
        yield instance
    engine.dispose()


HEADERS = "sku,product_name,marketplace,category,selling_price_gross,purchase_cost_net,shipping_cost_net,packaging_cost_net,other_cost_net,vat_rate,commission_rate,target_margin"
ROW = "000123,Example,Trendyol,Home,1200,500,50,20,10,20%,10%,30%"


def upload(client, content, filename="products.csv", **data):
    return client.post("/api/v1/imports/preview", files={"file": (filename, content, "application/octet-stream")}, data=data)


def test_csv_preview_confirm_and_repeat(client):
    response = upload(client, (HEADERS + "\n" + ROW + "\n").encode())
    assert response.status_code == 200
    preview = response.json()
    assert preview["valid_rows"] == 1
    assert client.get("/api/v1/products").json()["total"] == 0
    batch_id = preview["batch_id"]
    assert client.post(f"/api/v1/imports/{batch_id}/confirm", json={"policy": "INSERT_ONLY"}).json()["inserted"] == 1
    assert client.get("/api/v1/products").json()["items"][0]["sku"] == "000123"
    assert client.post(f"/api/v1/imports/{batch_id}/confirm", json={"policy": "INSERT_ONLY"}).status_code == 409


def test_preview_values_and_empty_rows(client):
    result = upload(client, (HEADERS + "\n\n" + ROW + "\n\n").encode()).json()
    assert result["total_rows"] == 1
    assert result["row_preview"][0]["row"] == 3
    assert result["row_preview"][0]["values"][0] == "000123"
    assert client.post(f"/api/v1/imports/{result['batch_id']}/confirm", json={"policy": "INSERT_ONLY"}).json()["inserted"] == 1


def test_header_only_and_no_valid_rows_cannot_be_confirmed(client):
    header_only = upload(client, (HEADERS + "\n").encode()).json()
    assert client.post(f"/api/v1/imports/{header_only['batch_id']}/confirm", json={"policy": "INSERT_ONLY"}).status_code == 422
    invalid = upload(client, (HEADERS + "\n" + ROW.replace("1200", "-1")).encode()).json()
    response = client.post(f"/api/v1/imports/{invalid['batch_id']}/confirm", json={"policy": "INSERT_ONLY", "import_valid_only": True})
    assert response.status_code == 422
    assert invalid["errors"][0]["original_value"] == "-1"
    assert client.get("/api/v1/products").json()["total"] == 0


def test_duplicate_invalid_and_conflicts(client):
    first = upload(client, (HEADERS + "\n" + ROW + "\n" + ROW).encode()).json()
    assert first["duplicate_rows"] == 1
    batch_id = first["batch_id"]
    assert client.post(f"/api/v1/imports/{batch_id}/confirm", json={"policy": "INSERT_ONLY"}).status_code == 422
    assert client.post(f"/api/v1/imports/{batch_id}/confirm", json={"policy": "INSERT_ONLY", "import_valid_only": True}).status_code == 200
    next_batch = upload(client, (HEADERS + "\n" + ROW).encode()).json()
    assert next_batch["existing_product_conflicts"] == 1
    assert client.post(f"/api/v1/imports/{next_batch['batch_id']}/confirm", json={"policy": "INSERT_ONLY"}).status_code == 409


def test_turkish_bom_mapping_and_numbers(client):
    headers = "Stok Kodu;Ürün Adı;Pazaryeri;Kategori;Satış Fiyatı;Alış Fiyatı;Kargo Ücreti;Paketleme Maliyeti;Diğer Giderler;KDV Oranı;Komisyon Oranı;Hedef Kâr Marjı"
    row = "00042;Örnek;Trendyol;Ev;1.250,50;500;50;20;10;%20;%10;%30"
    result = upload(client, (headers + "\n" + row).encode("utf-8-sig"), number_format="tr").json()
    assert result["valid_rows"] == 1
    assert result["missing_required_mappings"] == []
    assert client.post(f"/api/v1/imports/{result['batch_id']}/confirm", json={"policy": "INSERT_ONLY"}).status_code == 200
    assert Decimal(client.get("/api/v1/products").json()["items"][0]["selling_price_gross"]) == Decimal("1250.50")
    assert parse_number("12,5%", "tr", True) == "0.125"


def test_missing_mapping_and_bad_files(client):
    result = upload(client, b"sku,price\n001,1\n").json()
    assert "marketplace" in result["missing_required_mappings"]
    assert upload(client, b"data", "bad.xls").status_code == 422
    assert upload(client, b"not a workbook", "bad.xlsx").status_code == 422
    assert upload(client, b"a" * (10 * 1024 * 1024 + 1)).status_code == 413


def test_manual_mapping(client):
    result = upload(client, ("code," + ",".join(HEADERS.split(",")[1:]) + "\n" + ROW).encode()).json()
    assert "sku" in result["missing_required_mappings"]
    mapping = dict(result["suggested_mappings"])
    mapping["sku"] = 0
    mapped = client.post(f"/api/v1/imports/{result['batch_id']}/mapping", json={"mapping": mapping}).json()
    assert mapped["valid_rows"] == 1
    assert client.get(f"/api/v1/imports/{result['batch_id']}").json()["config"]["mapping"] == mapping


def test_duplicate_column_heading_requires_manual_mapping(client):
    duplicate_headers = HEADERS.replace("sku,", "sku,sku,")
    duplicate_row = ROW.replace("000123,", "000123,other,", 1)
    result = upload(client, (duplicate_headers + "\n" + duplicate_row).encode()).json()
    assert "sku" in result["mapping_conflicts"]
    assert "sku" in result["missing_required_mappings"]


def test_update_existing_requires_explicit_policy(client):
    original = upload(client, (HEADERS + "\n" + ROW).encode()).json()
    client.post(f"/api/v1/imports/{original['batch_id']}/confirm", json={"policy": "INSERT_ONLY"})
    changed_row = ROW.replace("Example", "Updated")
    next_batch = upload(client, (HEADERS + "\n" + changed_row).encode()).json()
    result = client.post(f"/api/v1/imports/{next_batch['batch_id']}/confirm", json={"policy": "UPDATE_EXISTING"})
    assert result.json()["updated"] == 1
    assert client.get("/api/v1/products").json()["items"][0]["product_name"] == "Updated"


def test_windows_1254_csv(client):
    headers = "Stok Kodu;Ürün Adı;Pazaryeri;Kategori;Satış Fiyatı;Alış Fiyatı;Kargo Ücreti;Paketleme Maliyeti;Diğer Giderler;KDV Oranı;Komisyon Oranı;Hedef Kâr Marjı"
    row = "00042;Örnek;Trendyol;Ev;1.250,50;500;50;20;10;%20;%10;%30"
    result = upload(client, (headers + "\n" + row).encode("cp1254"), number_format="tr")
    assert result.status_code == 200
    assert result.json()["valid_rows"] == 1


def test_expired_preview_cannot_be_confirmed(client):
    preview = upload(client, (HEADERS + "\n" + ROW).encode()).json()
    with Session(client.app.state.engine) as session:
        batch = session.get(ImportBatch, preview["batch_id"])
        batch.created_at = datetime.now(timezone.utc) - timedelta(days=8)
        session.commit()
    assert client.get(f"/api/v1/imports/{preview['batch_id']}").status_code == 410
    assert client.post(f"/api/v1/imports/{preview['batch_id']}/confirm", json={"policy": "INSERT_ONLY"}).status_code == 410
    assert client.get("/api/v1/products").json()["total"] == 0


def test_excel_formula_rejection(client):
    openpyxl = pytest.importorskip("openpyxl")
    pytest.importorskip("defusedxml")
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.append(HEADERS.split(","))
    sheet.append(ROW.split(","))
    sheet["E2"] = "=1+1"
    output = io.BytesIO()
    workbook.save(output)
    result = upload(client, output.getvalue(), "products.xlsx").json()
    assert result["invalid_rows"] == 1
    assert result["errors"][0]["code"] == "formula"
