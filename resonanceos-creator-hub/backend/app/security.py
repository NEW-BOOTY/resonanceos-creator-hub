from __future__ import annotations
import datetime as dt
import jwt
from passlib.context import CryptContext

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

def hash_password(pw: str) -> str:
    return pwd_context.hash(pw)

def verify_password(pw: str, pw_hash: str) -> bool:
    return pwd_context.verify(pw, pw_hash)

def mint_auth_token(secret: str, user_id: int, email: str, role: str, ttl_minutes: int = 120) -> str:
    now = dt.datetime.now(dt.timezone.utc)
    payload = {
        "typ": "auth",
        "sub": str(user_id),
        "email": email,
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int((now + dt.timedelta(minutes=ttl_minutes)).timestamp()),
    }
    return jwt.encode(payload, secret, algorithm="HS256")

def parse_auth_token(secret: str, token: str) -> dict:
    payload = jwt.decode(token, secret, algorithms=["HS256"])
    if payload.get("typ") != "auth":
        raise ValueError("Invalid token type")
    return payload

def mint_license_token(secret: str, user_id: int, asset_id: int, scope: str, provenance_hash: str, ttl_days: int = 365) -> str:
    now = dt.datetime.now(dt.timezone.utc)
    payload = {
        "typ": "license",
        "sub": str(user_id),
        "asset_id": asset_id,
        "scope": scope,
        "provenance_hash": provenance_hash,
        "iat": int(now.timestamp()),
        "exp": int((now + dt.timedelta(days=ttl_days)).timestamp()),
    }
    return jwt.encode(payload, secret, algorithm="HS256")

def parse_license_token(secret: str, token: str) -> dict:
    payload = jwt.decode(token, secret, algorithms=["HS256"])
    if payload.get("typ") != "license":
        raise ValueError("Invalid token type")
    return payload
