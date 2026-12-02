"""SAP-inspired independent ERP prototype. Quantities are integer units; money is paise."""
import os, secrets
from datetime import datetime, timezone
from contextlib import asynccontextmanager
from typing import Annotated
from fastapi import FastAPI, Depends, HTTPException
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from sqlalchemy import create_engine, ForeignKey, String, Integer, BigInteger, DateTime, CheckConstraint, UniqueConstraint, select, update, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, Session, sessionmaker
from pydantic import BaseModel, Field
from pathlib import Path

class Base(DeclarativeBase): pass
class Supplier(Base):
    __tablename__='suppliers'
    id:Mapped[int]=mapped_column(primary_key=True)
    name:Mapped[str]=mapped_column(String(120),unique=True)
class Material(Base):
    __tablename__='materials'
    sku:Mapped[str]=mapped_column(String(32),primary_key=True)
    name:Mapped[str]=mapped_column(String(120)); unit:Mapped[str]=mapped_column(String(16))
    stock:Mapped[int]=mapped_column(default=0); reorder:Mapped[int]=mapped_column(default=0)
    cost:Mapped[int]=mapped_column(default=0); supplier_id:Mapped[int|None]=mapped_column(ForeignKey('suppliers.id'))
    __table_args__=(CheckConstraint('stock >= 0 AND reorder >= 0 AND cost >= 0'),)
class BOM(Base):
    __tablename__='bom'
    product:Mapped[str]=mapped_column(ForeignKey('materials.sku'),primary_key=True)
    component:Mapped[str]=mapped_column(ForeignKey('materials.sku'),primary_key=True)
    units:Mapped[int]=mapped_column(); __table_args__=(CheckConstraint('units > 0 AND product <> component'),)
class Order(Base):
    __tablename__='sales_orders'
    id:Mapped[int]=mapped_column(primary_key=True); customer:Mapped[str]=mapped_column(String(120))
    product:Mapped[str]=mapped_column(ForeignKey('materials.sku')); qty:Mapped[int]=mapped_column()
    price:Mapped[int]=mapped_column(); status:Mapped[str]=mapped_column(String(32),default='NEW')
    __table_args__=(CheckConstraint('qty > 0 AND price > 0'),)
class Purchase(Base):
    __tablename__='purchase_orders'
    id:Mapped[int]=mapped_column(primary_key=True); order_id:Mapped[int]=mapped_column(ForeignKey('sales_orders.id'))
    sku:Mapped[str]=mapped_column(ForeignKey('materials.sku')); supplier_id:Mapped[int]=mapped_column(ForeignKey('suppliers.id'))
    qty:Mapped[int]=mapped_column(); cost:Mapped[int]=mapped_column(); status:Mapped[str]=mapped_column(String(24),default='REQUESTED')
    __table_args__=(UniqueConstraint('order_id','sku'),CheckConstraint('qty > 0 AND cost >= 0'))
class Production(Base):
    __tablename__='production_orders'
    id:Mapped[int]=mapped_column(primary_key=True); order_id:Mapped[int]=mapped_column(ForeignKey('sales_orders.id'),unique=True)
    qty:Mapped[int]=mapped_column(); status:Mapped[str]=mapped_column(String(24),default='IN_PROGRESS')
class Inspection(Base):
    __tablename__='inspections'
    id:Mapped[int]=mapped_column(primary_key=True); production_id:Mapped[int]=mapped_column(ForeignKey('production_orders.id'),unique=True)
    accepted:Mapped[int]=mapped_column(); rejected:Mapped[int]=mapped_column(); note:Mapped[str]=mapped_column(String(400))
class Invoice(Base):
    __tablename__='invoices'
    id:Mapped[int]=mapped_column(primary_key=True); order_id:Mapped[int]=mapped_column(ForeignKey('sales_orders.id'),unique=True)
    amount:Mapped[int]=mapped_column(BigInteger); status:Mapped[str]=mapped_column(String(24),default='UNPAID')
class Delivery(Base):
    __tablename__='deliveries'
    id:Mapped[int]=mapped_column(primary_key=True); order_id:Mapped[int]=mapped_column(ForeignKey('sales_orders.id'),unique=True)
    qty:Mapped[int]=mapped_column(); tracking:Mapped[str]=mapped_column(String(80),unique=True); status:Mapped[str]=mapped_column(String(24),default='DISPATCHED')
class Movement(Base):
    __tablename__='stock_movements'
    id:Mapped[int]=mapped_column(primary_key=True); sku:Mapped[str]=mapped_column(ForeignKey('materials.sku')); delta:Mapped[int]=mapped_column()
    reason:Mapped[str]=mapped_column(String(60)); order_id:Mapped[int|None]=mapped_column(ForeignKey('sales_orders.id'))
class Audit(Base):
    __tablename__='audit'
    id:Mapped[int]=mapped_column(primary_key=True); actor:Mapped[str]=mapped_column(String(30)); action:Mapped[str]=mapped_column(String(80)); ref:Mapped[str]=mapped_column(String(80))
    created:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))

ROLES={'admin','sales','procurement','warehouse','production','quality','finance'}
security=HTTPBasic()
def actor(credentials:Annotated[HTTPBasicCredentials,Depends(security)]):
    role=credentials.username
    expected=os.environ.get('ERP_PASSWORD_'+role.upper()) if role in ROLES else None
    if not expected or not secrets.compare_digest(credentials.password.encode(),expected.encode()):
        raise HTTPException(401,'Invalid credentials',headers={'WWW-Authenticate':'Basic'})
    return role
def require(*roles):
    def check(user:Annotated[str,Depends(actor)]):
        if user!='admin' and user not in roles: raise HTTPException(403,'Role not authorized')
        return user
    return check

def seed(s):
    if s.get(Material,'TSHIRT'): return
    s.add(Supplier(id=1,name='Demo Textile Supplier')); s.flush()
    s.add_all([Material(sku='FABRIC',name='Cotton fabric',unit='g',stock=100000,reorder=50000,cost=25,supplier_id=1),Material(sku='THREAD',name='Thread',unit='m',stock=10000,reorder=1000,cost=10,supplier_id=1),Material(sku='TSHIRT',name='Finished T-shirt',unit='pcs',stock=0,reorder=50,cost=0,supplier_id=None)]); s.flush()
    s.add_all([BOM(product='TSHIRT',component='FABRIC',units=200),BOM(product='TSHIRT',component='THREAD',units=5)])
    s.add_all([Movement(sku='FABRIC',delta=100000,reason='OPENING',order_id=None),Movement(sku='THREAD',delta=10000,reason='OPENING',order_id=None)])
    s.commit()

def conflict(msg): raise HTTPException(409,msg)
def get(s,cls,key):
    obj=s.get(cls,key,with_for_update=True)
    if obj is None: raise HTTPException(404,'Record not found')
    return obj
def log(s,user,action,ref): s.add(Audit(actor=user,action=action,ref=str(ref)))
def move(s,sku,delta,reason,oid):
    # Atomic conditional update prevents negative stock even with concurrent orders.
    stmt=update(Material).where(Material.sku==sku,Material.stock+delta>=0).values(stock=Material.stock+delta)
    if s.execute(stmt).rowcount!=1: conflict('Insufficient stock: '+sku)
    s.add(Movement(sku=sku,delta=delta,reason=reason,order_id=oid))
def row(obj): return {c.name:getattr(obj,c.name) for c in obj.__table__.columns}
class SalesInput(BaseModel):
    customer:str=Field(min_length=1,max_length=120); qty:int=Field(gt=0,le=1000000); price:int=Field(gt=0,le=1000000)
class InspectInput(BaseModel):
    accepted:int=Field(ge=0); rejected:int=Field(ge=0); note:str=Field(default='',max_length=400)
class DispatchInput(BaseModel): tracking:str=Field(min_length=1,max_length=80)

def create_app(url=None):
    url=url or os.environ.get('DATABASE_URL','sqlite:///erp.db')
    engine=create_engine(url,connect_args={'check_same_thread':False} if url.startswith('sqlite') else {})
    if url.startswith('sqlite'):
        from sqlalchemy import event
        @event.listens_for(engine,'connect')
        def fk(dbapi, record): dbapi.execute('PRAGMA foreign_keys=ON')
    factory=sessionmaker(engine,expire_on_commit=False)
    @asynccontextmanager
    async def lifespan(app):
        Base.metadata.create_all(engine)
        with factory() as s: seed(s)
        yield
        engine.dispose()
    app=FastAPI(title='Textile ERP | SAP-inspired simulation',lifespan=lifespan)
    def db():
        with factory() as s:
            try: yield s
            except Exception: s.rollback(); raise
    DB=Annotated[Session,Depends(db)]
    @app.get('/health')
    def health(): return {'status':'ok'}
    @app.get('/')
    def home(user:Annotated[str,Depends(actor)]): return FileResponse(Path(__file__).parent/'static'/'index.html')
    @app.get("/assets/plotly.js")
    def plotly_js():
        from plotly.offline import get_plotlyjs
        return Response(get_plotlyjs(),media_type="application/javascript")
    @app.get('/api/state')
    def state(s:DB,user:Annotated[str,Depends(actor)]):
        # Prototype: all authenticated roles may view operational data; audit is admin-only.
        classes={'suppliers':Supplier,'materials':Material,'bom':BOM,'orders':Order,'purchases':Purchase,'production':Production,'quality':Inspection,'invoices':Invoice,'deliveries':Delivery,'movements':Movement}
        if user=='admin': classes['audit']=Audit
        result={k:[row(x) for x in s.scalars(select(v))] for k,v in classes.items()}
        result['role']=user
        result['metrics']={'revenue_paise':sum(x['amount'] for x in result['invoices']),'cash_received_paise':sum(x['amount'] for x in result['invoices'] if x['status']=='PAID'),'purchase_expense_paise':sum(x['qty']*x['cost'] for x in result['purchases'] if x['status'] in ('RECEIVED','PAID')),'low_stock':sum(x['stock']<x['reorder'] for x in result['materials']),'rejected':sum(x['rejected'] for x in result['quality'])}
        return result
    @app.post('/api/orders',status_code=201)
    def order(data:SalesInput,s:DB,user:Annotated[str,Depends(require('sales'))]):
        if not data.customer.strip(): raise HTTPException(422,'Customer required')
        o=Order(customer=data.customer.strip(),product='TSHIRT',qty=data.qty,price=data.price);s.add(o);s.flush();log(s,user,'CREATE_SALES',o.id);s.commit();return row(o)
    @app.post('/api/orders/{oid}/plan')
    def plan(oid:int,s:DB,user:Annotated[str,Depends(require('production','procurement'))]):
        o=get(s,Order,oid)
        if o.status!='NEW': conflict('Order already planned')
        for b in s.scalars(select(BOM).where(BOM.product==o.product).order_by(BOM.component)):
            m=get(s,Material,b.component); shortage=max(0,b.units*o.qty-m.stock)
            if shortage: s.add(Purchase(order_id=oid,sku=m.sku,supplier_id=m.supplier_id,qty=shortage,cost=m.cost))
        o.status='PLANNED';log(s,user,'PLAN',oid);s.commit();return row(o)
    @app.post('/api/purchases/{pid}/{action}')
    def purchase(pid:int,action:str,s:DB,user:Annotated[str,Depends(actor)]):
        permissions={'approve':('procurement','REQUESTED','APPROVED'),'receive':('warehouse','APPROVED','RECEIVED'),'pay':('finance','RECEIVED','PAID')}
        if action not in permissions: raise HTTPException(404,'Unknown action')
        role,old,new=permissions[action]
        if user not in ('admin',role): raise HTTPException(403,'Role not authorized')
        p=get(s,Purchase,pid)
        if p.status!=old: conflict('Invalid purchase transition')
        if action=='receive': move(s,p.sku,p.qty,'GOODS_RECEIPT',p.order_id)
        p.status=new;log(s,user,'PURCHASE_'+action.upper(),pid);s.commit();return row(p)
    @app.post('/api/orders/{oid}/produce')
    def produce(oid:int,s:DB,user:Annotated[str,Depends(require('production'))]):
        o=get(s,Order,oid)
        if o.status!='PLANNED': conflict('Order must be planned')
        if s.scalar(select(func.count()).select_from(Purchase).where(Purchase.order_id==oid,Purchase.status.in_(['REQUESTED','APPROVED']))): conflict('Purchase receipts pending')
        for b in s.scalars(select(BOM).where(BOM.product==o.product).order_by(BOM.component)): move(s,b.component,-b.units*o.qty,'PRODUCTION_ISSUE',oid)
        p=Production(order_id=oid,qty=o.qty);s.add(p);o.status='IN_PRODUCTION';log(s,user,'START_PRODUCTION',oid);s.commit();return row(p)
    @app.post('/api/orders/{oid}/inspect')
    def inspect(oid:int,data:InspectInput,s:DB,user:Annotated[str,Depends(require('quality'))]):
        o=get(s,Order,oid)
        if o.status!='IN_PRODUCTION': conflict('Production not in progress')
        p=s.scalar(select(Production).where(Production.order_id==oid).with_for_update())
        if data.accepted+data.rejected!=p.qty: raise HTTPException(422,'Inspection totals must match production quantity')
        s.add(Inspection(production_id=p.id,accepted=data.accepted,rejected=data.rejected,note=data.note));p.status='COMPLETED'
        if data.accepted: move(s,o.product,data.accepted,'QUALITY_ACCEPTED',oid)
        o.status='READY' if data.rejected==0 else 'QUALITY_HOLD';log(s,user,'QUALITY_INSPECTION',oid);s.commit();return row(o)
    @app.post('/api/orders/{oid}/invoice')
    def invoice(oid:int,s:DB,user:Annotated[str,Depends(require('finance'))]):
        o=get(s,Order,oid)
        if o.status!='READY': conflict('Order not ready for invoicing')
        i=Invoice(order_id=oid,amount=o.qty*o.price);s.add(i);o.status='INVOICED';log(s,user,'INVOICE',oid);s.commit();return row(i)
    @app.post('/api/orders/{oid}/dispatch')
    def dispatch(oid:int,data:DispatchInput,s:DB,user:Annotated[str,Depends(require('warehouse'))]):
        o=get(s,Order,oid)
        if o.status!='INVOICED': conflict('Order must be invoiced')
        if s.scalar(select(Delivery).where(Delivery.tracking==data.tracking)): conflict('Tracking number already used')
        move(s,o.product,-o.qty,'DISPATCH',oid);d=Delivery(order_id=oid,qty=o.qty,tracking=data.tracking);s.add(d);o.status='DISPATCHED';log(s,user,'DISPATCH',oid);s.commit();return row(d)
    @app.post('/api/orders/{oid}/deliver')
    def deliver(oid:int,s:DB,user:Annotated[str,Depends(require('warehouse'))]):
        o=get(s,Order,oid)
        if o.status!='DISPATCHED': conflict('Order not dispatched')
        d=s.scalar(select(Delivery).where(Delivery.order_id==oid));d.status='DELIVERED';o.status='DELIVERED';log(s,user,'DELIVER',oid);s.commit();return row(d)
    @app.post('/api/invoices/{iid}/pay')
    def pay(iid:int,s:DB,user:Annotated[str,Depends(require('finance'))]):
        i=get(s,Invoice,iid)
        if i.status!='UNPAID': conflict('Invoice already paid')
        i.status='PAID';log(s,user,'INVOICE_PAYMENT',iid);s.commit();return row(i)
    return app
app=create_app()
