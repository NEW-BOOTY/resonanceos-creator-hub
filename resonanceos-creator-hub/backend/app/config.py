import os
from dataclasses import dataclass

def _get(name: str, default: str | None = None) -> str:
    val = os.getenv(name, default)
    if val is None or val == "":
        raise RuntimeError(f"Missing required env var: {name}")
    return val

@dataclass(frozen=True)
class Settings:
    postgres_db: str
    postgres_user: str
    postgres_password: str
    postgres_host: str
    postgres_port: int

    neo4j_uri: str
    neo4j_user: str
    neo4j_password: str

    minio_endpoint: str
    minio_access_key: str
    minio_secret_key: str
    minio_bucket: str

    auth_jwt_secret: str
    license_jwt_secret: str

    cors_origins: list[str]

    free_upload_limit: int
    pro_upload_limit: int
    enterprise_upload_limit: int

    platform_fee_bps: int

def load_settings() -> Settings:
    cors = _get("CORS_ORIGINS", "http://localhost:8080")
    cors_list = [c.strip() for c in cors.split(",") if c.strip()]

    return Settings(
        postgres_db=_get("POSTGRES_DB"),
        postgres_user=_get("POSTGRES_USER"),
        postgres_password=_get("POSTGRES_PASSWORD"),
        postgres_host=_get("POSTGRES_HOST", "postgres"),
        postgres_port=int(_get("POSTGRES_PORT", "5432")),

        neo4j_uri=_get("NEO4J_URI"),
        neo4j_user=_get("NEO4J_USER"),
        neo4j_password=_get("NEO4J_PASSWORD"),

        minio_endpoint=_get("MINIO_ENDPOINT"),
        minio_access_key=_get("MINIO_ACCESS_KEY"),
        minio_secret_key=_get("MINIO_SECRET_KEY"),
        minio_bucket=_get("MINIO_BUCKET", "assets"),

        auth_jwt_secret=_get("AUTH_JWT_SECRET"),
        license_jwt_secret=_get("LICENSE_JWT_SECRET"),

        cors_origins=cors_list,

        free_upload_limit=int(_get("FREE_UPLOAD_LIMIT", "2")),
        pro_upload_limit=int(_get("PRO_UPLOAD_LIMIT", "25")),
        enterprise_upload_limit=int(_get("ENTERPRISE_UPLOAD_LIMIT", "500")),

        platform_fee_bps=int(_get("PLATFORM_FEE_BPS", "2000")),
    )
