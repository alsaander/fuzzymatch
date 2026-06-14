from pydantic_settings import BaseSettings
from typing import Literal


class Settings(BaseSettings):
    app_name: str = "FuzzyMatch Pro"
    engine_version: str = "fmp-1.0.0"
    debug: bool = False

    db_dsn: str = "postgresql+asyncpg://fuzzymatch:fuzzymatch@localhost:5432/fuzzymatch"
    db_pool_min: int = 4
    db_pool_max: int = 20

    redis_dsn: str = "redis://localhost:6379/0"
    redis_token_prefix: str = "token:"

    jwt_secret: str = "change-me-in-production"
    jwt_algorithm: str = "HS256"
    jwt_expiry_minutes: int = 60

    pii_encryption_key: str = "change-me-in-production-must-be-32-bytes!"
    pii_encryption_salt: str = ""

    audit_export_bucket: str = "fuzzymatch-audit-exports"
    audit_retention_years: int = 7

    dev_mode: bool = True

    admin_api_key: str = ""

    cors_origins: str = "*"

    ingestion_schedule_hour: int = 2
    ingestion_schedule_minute: int = 0

    screening_default_lists: list[str] = [
        "OFAC_SDN", "EU_CONSOLIDATED", "UN_CONSOLIDATED", "PEP_GLOBAL"
    ]

    model_config = {"env_prefix": "FMP_", "env_file": ".env"}


settings = Settings()
