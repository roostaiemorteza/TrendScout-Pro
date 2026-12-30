from fastapi.testclient import TestClient
from openpyxl import load_workbook
from io import BytesIO

from trendscout_pro.backend.app.main import create_app


def test_read_only_demo_is_isolated_and_recreated(monkeypatch, tmp_path):
    operational = tmp_path / "must-not-exist.db"
    monkeypatch.setenv("TRENDSCOUT_DATABASE_PATH", str(operational))
    first_app = create_app(demo=True)
    with TestClient(first_app) as a, TestClient(first_app) as b:
        assert a.get('/api/v1/meta').json() == {'demo': True, 'read_only': True}
        assert a.get('/health').json()['status'] == 'ok'
        products = a.get('/api/v1/products?page_size=100').json()['items']
        assert len(products) == 56 and all(p['sku'].startswith('DEMO-') for p in products)
        assert a.post('/api/v1/products', json={}).status_code == 403
        assert a.post('/api/v1/samples/load', json={'confirm_mix': True}).status_code == 403
        assert a.post('/api/v1/imports/preview', files={'file': ('secret.csv', b'data')}).status_code == 403
        assert a.patch('/api/v1/settings', json={'language': 'en'}).status_code == 403
        assert a.post('/api/v1/scenarios', json={}).status_code == 403
        assert a.post('/api/v1/demo/reset').status_code == 403
        assert a.delete('/api/v1/products/1').status_code == 403
        assert b.get('/api/v1/products?page_size=100').json()['items'] == products
        assert b.get('/api/v1/settings').json()['language'] == 'tr'
        product_id = products[0]['id']
        assert a.post('/api/v1/pricing/batch', json={'product_ids': [product_id], 'target_margin': '0.20'}).status_code == 200
        assert a.post('/api/v1/scenarios/compare', json={'product_ids': [product_id], 'shipping_cost': '40'}).status_code == 200
        bad = a.post('/api/v1/pricing/batch', json={'product_ids': ['private-value']})
        assert bad.status_code == 422 and 'private-value' not in bad.text and bad.json()['error']['details'] == []
        assert a.post('/api/v1/pricing/batch', content=b'x' * 17000).status_code == 413
        workbook = load_workbook(BytesIO(a.get('/api/v1/reports/analysis.xlsx').content), read_only=True)
        assert 'Product Analysis' in workbook.sheetnames
        assert workbook['Product Analysis'].max_row == 57
    assert not operational.exists()
    with TestClient(create_app(demo=True)) as restarted:
        assert restarted.get('/api/v1/products?page_size=100').json()['total'] == 56
        assert restarted.get('/api/v1/settings').json()['language'] == 'tr'


def test_demo_refuses_injected_engine():
    import pytest
    from trendscout_pro.backend.app.database import make_engine
    with pytest.raises(ValueError):
        create_app(engine=make_engine('sqlite:///:memory:'), demo=True)


def test_unexpected_demo_error_does_not_expose_exception(monkeypatch):
    import trendscout_pro.backend.app.main as main

    def fail(*_args, **_kwargs):
        raise RuntimeError('private internal exception')

    app = create_app(demo=True)
    monkeypatch.setattr(main, 'pricing_response', fail)
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get('/api/v1/pricing/products/1')
        assert response.status_code == 500
        assert response.json()['error']['code'] == 'INTERNAL_ERROR'
        assert 'private internal exception' not in response.text
