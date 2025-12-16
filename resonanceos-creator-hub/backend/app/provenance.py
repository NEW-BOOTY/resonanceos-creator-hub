from __future__ import annotations
import hashlib
import datetime as dt

def sha256_hex(data: bytes) -> str:
    h = hashlib.sha256()
    h.update(data)
    return h.hexdigest()

def compute_provenance_hash(content_sha256: str, creator_user_id: int, title: str, ts: dt.datetime) -> str:
    base = f"{content_sha256}|{creator_user_id}|{title}|{int(ts.timestamp())}".encode("utf-8")
    return sha256_hex(base)

def make_provenance_mark(provenance_hash: str) -> str:
    # Deterministic, human-visible provenance marker (data-level watermark)
    return f"RES-OS::PROVENANCE::{provenance_hash[:16]}::{provenance_hash[16:32]}"
