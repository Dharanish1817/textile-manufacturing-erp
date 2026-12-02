from fastapi.testclient import TestClient
import pytest
from app import create_app
@pytest.fixture
def client(tmp_path,monkeypatch):
    monkeypatch.setenv('ERP_PASSWORD_ADMIN','testing-admin')
    monkeypatch.setenv('ERP_PASSWORD_SALES','testing-sales')
    import os
    url=os.getenv('TEST_DATABASE_URL',f'sqlite:///{tmp_path}/test.db')
    app=create_app(url)
    if 'TEST_DATABASE_URL' in os.environ:
        from sqlalchemy import create_engine
        from app import Base
        engine=create_engine(url)
        assert engine.url.database and engine.url.database.endswith("_test"), "Use disposable _test database only"
        Base.metadata.drop_all(engine); engine.dispose()
    with TestClient(app) as c:
        c.auth=('admin','testing-admin'); yield c

def post(c,path,data=None,code=200):
    r=c.post('/api/'+path,json=data); assert r.status_code==code,r.text;return r.json()
def create(c,qty=1000): return post(c,'orders',{'customer':'Demo Retail','qty':qty,'price':35000},201)['id']
def state(c): return c.get('/api/state').json()
def test_full_cycle(client):
    c=client; oid=create(c); post(c,f'orders/{oid}/plan'); p=state(c)['purchases'][0]; assert p['qty']==100000
    post(c,f'orders/{oid}/produce',code=409)
    post(c,f'purchases/{p["id"]}/receive',code=409)
    for a in ('approve','receive','pay'): post(c,f'purchases/{p["id"]}/{a}')
    post(c,f'purchases/{p["id"]}/receive',code=409)
    post(c,f'orders/{oid}/produce');post(c,f'orders/{oid}/inspect',{'accepted':999,'rejected':0},422)
    post(c,f'orders/{oid}/inspect',{'accepted':1000,'rejected':0}); inv=post(c,f'orders/{oid}/invoice')
    assert inv['amount']==35000000
    post(c,f'orders/{oid}/dispatch',{'tracking':'DEMO-001'});post(c,f'orders/{oid}/deliver');post(c,f'invoices/{inv["id"]}/pay')
    data=state(c); assert data['orders'][0]['status']=='DELIVERED'; assert data['metrics']['cash_received_paise']==35000000
    assert {m['sku']:m['stock'] for m in data['materials']}=={'FABRIC':0,'THREAD':5000,'TSHIRT':0}
    assert sum(m['delta'] for m in data['movements'] if m['sku']=='FABRIC')==0
    assert len(data['audit'])==11

def test_quality_hold(client):
    c=client;oid=create(c,10);post(c,f'orders/{oid}/plan');post(c,f'orders/{oid}/produce');post(c,f'orders/{oid}/inspect',{'accepted':9,'rejected':1,'note':'Seam defect'});post(c,f'orders/{oid}/invoice',code=409);assert state(c)['metrics']['rejected']==1

def test_auth_and_roles(client):
    c=client; assert c.get('/api/state',auth=('admin','bad')).status_code==401
    c.auth=('sales','testing-sales');oid=create(c);post(c,f'orders/{oid}/plan',code=403);assert 'audit' not in state(c)

def test_atomic_insufficient_stock(client):
    c=client; a=create(c,400);b=create(c,400);post(c,f'orders/{a}/plan');post(c,f'orders/{b}/plan');post(c,f'orders/{a}/produce');before=state(c);post(c,f'orders/{b}/produce',code=409);after=state(c);assert before['materials']==after['materials'];assert before['production']==after['production']

def test_invalid_transitions(client):
    c=client;oid=create(c,10);post(c,f'orders/{oid}/invoice',code=409);post(c,f'orders/{oid}/dispatch',{'tracking':'X'},409);post(c,f'orders/{oid}/plan');post(c,f'orders/{oid}/plan',code=409)

def test_ui(client):
    assert 'Textile ERP' in client.get('/').text
