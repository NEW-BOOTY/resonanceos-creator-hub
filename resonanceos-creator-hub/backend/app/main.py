import os, json, uuid, datetime as dt, hashlib, time
from typing import Optional, List
from fastapi import FastAPI, Depends, HTTPException, Header, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import create_engine, String, Integer, BigInteger, Boolean, ForeignKey, Text, DateTime, select
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker
from neo4j import GraphDatabase
import boto3, jwt
from passlib.context import CryptContext

# --- CONFIG ---
POSTGRES_URL = f"postgresql+psycopg://{os.getenv('POSTGRES_USER')}:{os.getenv('POSTGRES_PASSWORD')}@{os.getenv('POSTGRES_HOST')}:5432/{os.getenv('POSTGRES_DB')}"
NEO_URI = os.getenv("NEO4J_URI")
NEO_AUTH = (os.getenv("NEO4J_USER"), os.getenv("NEO4J_PASSWORD"))
MINIO_CONF = {
    "endpoint_url": f"http://{os.getenv('MINIO_ENDPOINT')}",
    "aws_access_key_id": os.getenv("MINIO_ACCESS_KEY"),
    "aws_secret_access_key": os.getenv("MINIO_SECRET_KEY")
}
JWT_SECRET = os.getenv("AUTH_JWT_SECRET")

# --- DB ---
engine = create_engine(POSTGRES_URL)
SessionLocal = sessionmaker(bind=engine)
class Base(DeclarativeBase): pass

class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String, unique=True)
    password_hash: Mapped[str] = mapped_column(String)
    role: Mapped[str] = mapped_column(String)
    wallet_balance: Mapped[int] = mapped_column(Integer, default=0)

class Asset(Base):
    __tablename__ = "assets"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    creator_id: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String)
    price_cents: Mapped[int] = mapped_column(Integer)
    provenance_hash: Mapped[str] = mapped_column(String)
    object_key: Mapped[str] = mapped_column(String)

class Order(Base):
    __tablename__ = "orders"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    buyer_id: Mapped[int] = mapped_column(Integer)
    asset_id: Mapped[int] = mapped_column(Integer)
    amount_cents: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=dt.datetime.utcnow)

class License(Base):
    __tablename__ = "licenses"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer)
    asset_id: Mapped[int] = mapped_column(Integer)
    license_key: Mapped[str] = mapped_column(Text)

# --- UTILS ---
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
def get_db():
    db = SessionLocal()
    try: yield db
    finally: db.close()

def get_user(auth: str = Header(None)):
    if not auth: raise HTTPException(401)
    try: return jwt.decode(auth.split(" ")[1], JWT_SECRET, algorithms=["HS256"])
    except: raise HTTPException(401)

# --- API ---
app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

@app.on_event("startup")
def startup():
    # Wait for DB
    for _ in range(30):
        try:
            with engine.connect() as c: c.execute(select(1))
            break
        except: time.sleep(1)
    Base.metadata.create_all(engine)
    # Init MinIO
    s3 = boto3.client("s3", **MINIO_CONF)
    try: s3.create_bucket(Bucket=os.getenv("MINIO_BUCKET"))
    except: pass

@app.get("/healthz")
def health(): return {"status": "ok"}

class LoginReq(BaseModel):
    email: str
    password: str

@app.post("/api/auth/register")
def register(req: LoginReq, db=Depends(get_db)):
    u = User(email=req.email, password_hash=pwd_context.hash(req.password), role="creator", wallet_balance=100000)
    db.add(u)
    db.commit()
    # Graph Node
    with GraphDatabase.driver(NEO_URI, auth=NEO_AUTH) as driver:
        driver.execute_query("MERGE (u:User {email: $email})", email=req.email)
    return {"id": u.id}

@app.post("/api/auth/login")
def login(req: LoginReq, db=Depends(get_db)):
    u = db.execute(select(User).where(User.email == req.email)).scalars().first()
    if not u or not pwd_context.verify(req.password, u.password_hash): raise HTTPException(401)
    token = jwt.encode({"sub": u.id, "email": u.email, "role": u.role}, JWT_SECRET, algorithm="HS256")
    return {"token": token, "user": {"email": u.email, "balance": u.wallet_balance}}

@app.post("/api/assets/upload")
def upload(title: str, price_cents: int, file: UploadFile, user=Depends(get_user), db=Depends(get_db)):
    content = file.file.read()
    phash = hashlib.sha256(content + str(user['sub']).encode()).hexdigest()
    key = f"{uuid.uuid4()}-{file.filename}"
    
    # S3
    s3 = boto3.client("s3", **MINIO_CONF)
    s3.put_object(Bucket=os.getenv("MINIO_BUCKET"), Key=key, Body=content)
    
    # DB
    asset = Asset(creator_id=user['sub'], title=title, price_cents=price_cents, provenance_hash=phash, object_key=key)
    db.add(asset)
    db.commit()
    
    # Graph (Provenance)
    with GraphDatabase.driver(NEO_URI, auth=NEO_AUTH) as driver:
        driver.execute_query(
            "MATCH (u:User {email: $email}) MERGE (a:Asset {hash: $hash, title: $title}) MERGE (u)-[:CREATED {ts: datetime()}]->(a)",
            email=user['email'], hash=phash, title=title
        )
    return {"id": asset.id, "hash": phash}

@app.get("/api/assets/list")
def list_assets(db=Depends(get_db)):
    return db.execute(select(Asset)).scalars().all()

@app.post("/api/marketplace/buy")
def buy(asset_id: int, user=Depends(get_user), db=Depends(get_db)):
    # Transaction
    asset = db.get(Asset, asset_id)
    buyer = db.get(User, user['sub'])
    creator = db.get(User, asset.creator_id)
    
    if buyer.wallet_balance < asset.price_cents: raise HTTPException(400, "Insufficient funds")
    
    # Money Movement
    royalty = int(asset.price_cents * 0.8) # 80% to creator
    buyer.wallet_balance -= asset.price_cents
    creator.wallet_balance += royalty
    
    # License Minting
    lic_key = jwt.encode({"asset": asset.id, "owner": buyer.id, "type": "commercial"}, JWT_SECRET)
    db.add(License(user_id=buyer.id, asset_id=asset.id, license_key=lic_key))
    db.add(Order(buyer_id=buyer.id, asset_id=asset.id, amount_cents=asset.price_cents))
    db.commit()
    
    # Graph (Ownership)
    with GraphDatabase.driver(NEO_URI, auth=NEO_AUTH) as driver:
        driver.execute_query(
            "MATCH (u:User {email: $email}), (a:Asset {hash: $hash}) MERGE (u)-[:PURCHASED]->(a)",
            email=user['email'], hash=asset.provenance_hash
        )
    return {"license": lic_key}

@app.get("/api/royalties/ledger")
def ledger(user=Depends(get_user), db=Depends(get_db)):
    # Simple view of orders for assets created by user
    assets = db.execute(select(Asset.id).where(Asset.creator_id == user['sub'])).scalars().all()
    orders = db.execute(select(Order).where(Order.asset_id.in_(assets))).scalars().all()
    return {"balance": db.get(User, user['sub']).wallet_balance, "history": orders}
