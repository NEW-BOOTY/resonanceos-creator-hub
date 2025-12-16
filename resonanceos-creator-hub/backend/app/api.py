from __future__ import annotations
import json
import uuid
import datetime as dt
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Header, UploadFile, File
from pydantic import BaseModel, Field
from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError

from app.config import load_settings
from app.db import session_local
from app.models import User, Subscription, Asset, Order, LicenseGrant, EventOutbox, RoyaltyLedger
from app.security import hash_password, verify_password, mint_auth_token, parse_auth_token, mint_license_token, parse_license_token
from app.provenance import sha256_hex, compute_provenance_hash, make_provenance_mark
from app.storage import make_s3_client, ensure_bucket, put_object, presign_get
from app.graph import Graph

router = APIRouter()

def settings():
    return load_settings()

def get_db():
    db = session_local()
    try:
        yield db
    finally:
        db.close()

def auth_user(authorization: Optional[str] = Header(default=None)) -> dict:
    s = settings()
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing Bearer token")
    token = authorization.split(" ", 1)[1].strip()
    try:
        return parse_auth_token(s.auth_jwt_secret, token)
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid token")

def get_plan(db, user_id: int) -> str:
    sub = db.execute(select(Subscription).where(Subscription.user_id == user_id, Subscription.status == "active")).scalars().first()
    return sub.plan if sub else "free"

def upload_limit_for(plan: str) -> int:
    s = settings()
    if plan == "enterprise":
        return s.enterprise_upload_limit
    if plan == "pro":
        return s.pro_upload_limit
    return s.free_upload_limit

class RegisterReq(BaseModel):
    email: str
    password: str = Field(min_length=8)
    display_name: str
    role: str = Field(default="creator")

class LoginReq(BaseModel):
    email: str
    password: str

class PlanReq(BaseModel):
    plan: str = Field(pattern="^(free|pro|enterprise)$")

class AssetCreateMeta(BaseModel):
    title: str
    description: str = ""
    asset_type: str = "software_module"
    price_cents: int = 1000
    is_listed: bool = True
    royalty_bps_creator: int = 8000

class PurchaseReq(BaseModel):
    asset_id: int

class LicenseReq(BaseModel):
    asset_id: int
    scope: str = "use"

@router.get("/healthz")
def healthz():
    return {"ok": True}

@router.post("/auth/register")
def register(req: RegisterReq, db=Depends(get_db)):
    if req.role not in ("creator", "enterprise", "admin"):
        raise HTTPException(status_code=400, detail="Invalid role")
    u = User(
        email=req.email.lower().strip(),
        password_hash=hash_password(req.password),
        display_name=req.display_name.strip(),
        role=req.role,
    )
    db.add(u)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Email already exists")

    # default subscription free
    db.add(Subscription(user_id=u.id, plan="free", status="active"))
    db.commit()

    # graph upsert
    s = settings()
    g = Graph(s.neo4j_uri, s.neo4j_user, s.neo4j_password)
    try:
        g.upsert_user(u.id, u.email, u.display_name)
    finally:
        g.close()

    return {"id": u.id, "email": u.email, "display_name": u.display_name, "role": u.role}

@router.post("/auth/login")
def login(req: LoginReq, db=Depends(get_db)):
    u = db.execute(select(User).where(User.email == req.email.lower().strip())).scalars().first()
    if not u or not verify_password(req.password, u.password_hash):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    s = settings()
    token = mint_auth_token(s.auth_jwt_secret, u.id, u.email, u.role)
    return {"token": token, "user": {"id": u.id, "email": u.email, "display_name": u.display_name, "role": u.role}}

@router.post("/subscriptions/set")
def set_plan(req: PlanReq, me=Depends(auth_user), db=Depends(get_db)):
    user_id = int(me["sub"])
    sub = db.execute(select(Subscription).where(Subscription.user_id == user_id, Subscription.status == "active")).scalars().first()
    if not sub:
        sub = Subscription(user_id=user_id, plan=req.plan, status="active")
        db.add(sub)
    else:
        sub.plan = req.plan
    db.commit()
    return {"user_id": user_id, "plan": req.plan, "status": "active"}

@router.post("/assets/upload")
def upload_asset(
    meta_json: str,
    file: UploadFile = File(...),
    me=Depends(auth_user),
    db=Depends(get_db),
):
    user_id = int(me["sub"])
    plan = get_plan(db, user_id)
    limit = upload_limit_for(plan)

    count = db.execute(select(func.count()).select_from(Asset).where(Asset.creator_user_id == user_id)).scalar_one()
    if count >= limit:
        raise HTTPException(status_code=402, detail=f"Upload limit reached for plan={plan}. Upgrade to increase limits.")

    try:
        meta = AssetCreateMeta.model_validate_json(meta_json)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid meta_json")

    content = file.file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Empty file")

    content_sha = sha256_hex(content)
    now = dt.datetime.now(dt.timezone.utc)
    prov_hash = compute_provenance_hash(content_sha, user_id, meta.title.strip(), now)
    prov_mark = make_provenance_mark(prov_hash)

    key = f"{user_id}/{uuid.uuid4().hex}/{file.filename}"
    s = settings()
    s3 = make_s3_client(s.minio_endpoint, s.minio_access_key, s.minio_secret_key)
    ensure_bucket(s3, s.minio_bucket)
    put_object(s3, s.minio_bucket, key, content, content_type=file.content_type or "application/octet-stream")

    a = Asset(
        creator_user_id=user_id,
        title=meta.title.strip(),
        description=meta.description,
        asset_type=meta.asset_type,
        price_cents=int(meta.price_cents),
        is_listed=bool(meta.is_listed),
        object_key=key,
        content_sha256=content_sha,
        provenance_hash=prov_hash,
        provenance_mark=prov_mark,
        royalty_bps_creator=int(meta.royalty_bps_creator),
        created_at=now,
    )
    db.add(a)
    db.commit()

    # provenance graph updates
    g = Graph(s.neo4j_uri, s.neo4j_user, s.neo4j_password)
    try:
        g.upsert_asset(a.id, a.title, a.provenance_hash, a.provenance_mark)
        g.link_created(user_id, a.id)
    finally:
        g.close()

    return {"asset_id": a.id, "provenance_hash": a.provenance_hash, "provenance_mark": a.provenance_mark}

@router.get("/assets/list")
def list_assets(me=Depends(auth_user), db=Depends(get_db)):
    rows = db.execute(select(Asset).order_by(Asset.created_at.desc()).limit(100)).scalars().all()
    return {"assets": [
        {
            "id": r.id,
            "title": r.title,
            "description": r.description,
            "asset_type": r.asset_type,
            "price_cents": r.price_cents,
            "is_listed": r.is_listed,
            "creator_user_id": r.creator_user_id,
            "provenance_mark": r.provenance_mark,
        } for r in rows
    ]}

@router.get("/assets/download_url/{asset_id}")
def download_url(asset_id: int, me=Depends(auth_user), db=Depends(get_db)):
    user_id = int(me["sub"])
    # Must have license grant or have purchased
    lg = db.execute(select(LicenseGrant).where(LicenseGrant.user_id == user_id, LicenseGrant.asset_id == asset_id)).scalars().first()
    if not lg:
        raise HTTPException(status_code=403, detail="No license grant found for asset")
    a = db.execute(select(Asset).where(Asset.id == asset_id)).scalars().first()
    if not a:
        raise HTTPException(status_code=404, detail="Asset not found")
    s = settings()
    s3 = make_s3_client(s.minio_endpoint, s.minio_access_key, s.minio_secret_key)
    url = presign_get(s3, s.minio_bucket, a.object_key, expires_seconds=900)
    return {"url": url, "expires_seconds": 900}

@router.post("/marketplace/purchase")
def purchase(req: PurchaseReq, me=Depends(auth_user), db=Depends(get_db)):
    buyer_id = int(me["sub"])
    a = db.execute(select(Asset).where(Asset.id == req.asset_id, Asset.is_listed == True)).scalars().first()
    if not a:
        raise HTTPException(status_code=404, detail="Listed asset not found")

    o = Order(buyer_user_id=buyer_id, asset_id=a.id, amount_cents=a.price_cents, status="paid")
    db.add(o)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        # already purchased: just return existing license
        existing = db.execute(select(LicenseGrant).where(LicenseGrant.user_id == buyer_id, LicenseGrant.asset_id == a.id)).scalars().first()
        if existing:
            return {"order": "existing", "license_token": existing.license_token}
        raise HTTPException(status_code=409, detail="Purchase already exists")

    # Mint license token
    s = settings()
    lic_token = mint_license_token(s.license_jwt_secret, buyer_id, a.id, "use", a.provenance_hash, ttl_days=3650)

    lg = LicenseGrant(user_id=buyer_id, asset_id=a.id, scope="use", expires_at=None, license_token=lic_token)
    db.add(lg)

    # Emit outbox event for royalty distribution
    payload = {"order_id": o.id, "asset_id": a.id, "buyer_user_id": buyer_id, "amount_cents": a.price_cents}
    db.add(EventOutbox(event_type="order.paid", payload_json=json.dumps(payload), processed=False))

    db.commit()

    # Graph updates
    g = Graph(s.neo4j_uri, s.neo4j_user, s.neo4j_password)
    try:
        g.upsert_user(buyer_id, me.get("email", ""), me.get("email", "buyer"))
        g.link_purchase(buyer_id, a.id, o.id)
        g.link_license(buyer_id, a.id, "use")
    finally:
        g.close()

    return {"order_id": o.id, "license_token": lic_token}

@router.post("/licensing/verify")
def verify_license(token: str):
    s = settings()
    try:
        payload = parse_license_token(s.license_jwt_secret, token)
        return {"valid": True, "payload": payload}
    except Exception as e:
        return {"valid": False, "error": str(e)}

@router.get("/royalties/ledger")
def royalties(me=Depends(auth_user), db=Depends(get_db)):
    user_id = int(me["sub"])
    rows = db.execute(select(RoyaltyLedger).where(RoyaltyLedger.beneficiary_user_id == user_id).order_by(RoyaltyLedger.created_at.desc()).limit(200)).scalars().all()
    bal = sum([r.amount_cents for r in rows])
    return {"balance_cents": bal, "entries": [
        {
            "id": r.id,
            "asset_id": r.asset_id,
            "order_id": r.order_id,
            "amount_cents": r.amount_cents,
            "entry_type": r.entry_type,
            "created_at": r.created_at.isoformat(),
        } for r in rows
    ]}

@router.get("/provenance/asset/{asset_id}")
def provenance(asset_id: int):
    s = settings()
    g = Graph(s.neo4j_uri, s.neo4j_user, s.neo4j_password)
    try:
        paths = g.provenance_subgraph(asset_id)
        return {"asset_id": asset_id, "paths": paths}
    finally:
        g.close()
