from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from trendscout_pro.backend.app.database import Base, make_engine
from trendscout_pro.backend.app.main import create_app
from trendscout_pro.backend.app.products import scaled


@pytest.fixture
def client():
    engine = make_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)"))
        connection.execute(text("INSERT INTO alembic_version VALUES ('0001_products')"))
    with TestClient(create_app(engine)) as instance:
        yield instance
    engine.dispose()


@pytest.fixture
def payload():
    return {"sku": "000123", "marketplace": "Trendyol", "product_name": "Example", "category": "Home", "selling_price_gross": "1200.00", "purchase_cost_net": "500.00", "shipping_cost_net": "50.00", "packaging_cost_net": "20.00", "other_cost_net": "10.00", "vat_rate": "0.20", "commission_rate": "0.10", "target_margin": "0.30"}


def test_product_lifecycle_and_pricing(client, payload):
    created = client.post("/api/v1/products", json=payload)
    assert created.status_code == 201
    product = created.json()
    assert product["sku"] == "000123"
    product_id = product["id"]
    result = client.get(f"/api/v1/pricing/products/{product_id}")
    assert result.status_code == 200
    assert Decimal(result.json()["contribution_profit"]) == Decimal("300")
    assert Decimal(result.json()["suggested_price_gross"]) == Decimal("1200")
    assert client.get(f"/api/v1/products/{product_id}").json()["selling_price_gross"] == "1200"
    updated = client.patch(f"/api/v1/products/{product_id}", json={"product_name": "Changed"})
    assert updated.status_code == 200
    assert updated.json()["product_name"] == "Changed"
    assert client.delete(f"/api/v1/products/{product_id}").status_code == 204
    assert client.get(f"/api/v1/products/{product_id}").status_code == 404


def test_invalid_and_duplicate_products(client, payload):
    assert client.post("/api/v1/products", json=payload).status_code == 201
    assert client.post("/api/v1/products", json={**payload, "sku": " 000123 "}).status_code == 409
    assert client.post("/api/v1/products", json={**payload, "vat_rate": "2"}).status_code == 422
    assert client.post("/api/v1/products", json={**payload, "purchase_cost_net": 1.2}).status_code == 422
    assert client.patch("/api/v1/products/1", json={"quantity_sold": -1}).status_code == 422


def test_health_search_batch_and_dashboard(client, payload):
    assert client.get("/health").json() == {"status": "ok", "database": "ok"}
    assert client.get("/api/v1/dashboard").json()["product_count"] == 0
    first = client.post("/api/v1/products", json=payload).json()
    client.post("/api/v1/products", json={**payload, "sku": "two", "product_name": "Second"})
    response = client.get("/api/v1/products", params={"search": "000", "page_size": 1})
    assert response.json()["total"] == 1
    assert response.json()["items"][0]["sku"] == "000123"
    batch = client.post("/api/v1/pricing/batch", json={"product_ids": [first["id"]]})
    assert Decimal(batch.json()["items"][0]["pricing"]["contribution_profit"]) == Decimal("300")
    assert client.get("/api/v1/dashboard").json()["profitable_product_count"] == 2


def test_foreign_keys_and_storage_bounds(client):
    with client.app.state.engine.connect() as connection:
        assert connection.execute(text("PRAGMA foreign_keys")).scalar() == 1
    assert scaled(Decimal("125.75"), 100) == 12575
    assert scaled(Decimal("0.125"), 1000000) == 125000
    with pytest.raises(ValueError):
        scaled(Decimal(2**63), 1)


def test_health_requires_migration():
    engine = make_engine("sqlite:///:memory:")
    with TestClient(create_app(engine)) as client:
        assert client.get("/health").status_code == 503
    engine.dispose()


def test_initial_migration(tmp_path, monkeypatch):
    from alembic import command
    from alembic.config import Config
    from trendscout_pro.backend.app.database import BACKEND

    database = tmp_path / "migration.db"
    monkeypatch.setenv("TRENDSCOUT_DATABASE_PATH", str(database))
    command.upgrade(Config(str(BACKEND / "alembic.ini")), "head")
    engine = make_engine(f"sqlite:///{database.as_posix()}")
    with TestClient(create_app(engine)) as instance:
        assert instance.get("/health").status_code == 200
    engine.dispose()
