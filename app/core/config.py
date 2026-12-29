"""Application settings loaded and validated via Pydantic Settings."""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_INSECURE_SECRET_MARKERS = (
    "replace_with",
    "change_me",
    "changeme",
    "dev-secret",
    "insecure",
    "secret",
)


class Settings(BaseSettings):
    """Runtime configuration backed by environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = Field(default="Inventory Reservation Engine")
    app_env: str = Field(default="development")
    app_debug: bool = Field(default=False)
    app_version: str = Field(default="4.0.0")
    api_v1_prefix: str = Field(default="/api/v1")
    log_level: str = Field(default="INFO")
    enable_docs: bool = Field(default=True)

    # Database
    database_url: str = Field(
        ...,
        description="PostgreSQL SQLAlchemy URL using postgresql+psycopg://",
    )
    db_pool_size: int = Field(default=10, ge=1, le=200)
    db_max_overflow: int = Field(default=5, ge=0, le=200)
    db_pool_timeout: int = Field(default=10, ge=1)
    db_lock_timeout_ms: int = Field(default=5000, ge=100, le=60000)
    db_statement_timeout_ms: int = Field(default=15000, ge=500, le=120000)

    # Redis & Celery
    redis_url: str = Field(default="redis://localhost:6379/0")
    celery_broker_url: str = Field(default="redis://localhost:6379/1")
    celery_result_backend: str = Field(default="redis://localhost:6379/2")
    redis_events_channel: str = Field(default="ire:inventory_events")

    # Authentication & Security
    jwt_secret_key: str = Field(
        default="dev-only-insecure-secret-key-do-not-use-in-production-32bytes",
        min_length=32,
    )
    jwt_algorithm: str = Field(default="HS256")
    jwt_issuer: str = Field(default="inventory-reservation-engine")
    jwt_audience: str = Field(default="inventory-reservation-clients")
    access_token_expire_minutes: int = Field(default=15, ge=1, le=1440)
    refresh_token_expire_days: int = Field(default=7, ge=1, le=90)
    cookie_secure: bool = Field(default=False)
    cookie_samesite: str = Field(default="lax")
    cors_allowed_origins: str = Field(default="http://localhost:5173,http://localhost:8080")
    trusted_proxies: str = Field(default="127.0.0.1,::1")
    max_request_body_bytes: int = Field(default=1_048_576, ge=1024, le=10_485_760)
    metrics_enabled: bool = Field(default=True)
    metrics_api_key: str | None = Field(default=None)

    # Rate Limiting (fail-closed on auth & sensitive writes when Redis unavailable)
    rate_limit_enabled: bool = Field(default=True)
    login_rate_limit: int = Field(default=5, ge=1, le=1000)
    login_rate_limit_window_seconds: int = Field(default=900, ge=10)
    read_rate_limit: int = Field(default=120, ge=1, le=10000)
    read_rate_limit_window_seconds: int = Field(default=60, ge=10)
    reservation_rate_limit: int = Field(default=30, ge=1, le=5000)
    reservation_rate_limit_window_seconds: int = Field(default=60, ge=10)
    bulk_reservation_rate_limit: int = Field(default=10, ge=1, le=1000)
    bulk_reservation_rate_limit_window_seconds: int = Field(default=60, ge=10)
    admin_rate_limit: int = Field(default=60, ge=1, le=5000)
    admin_rate_limit_window_seconds: int = Field(default=60, ge=10)

    # Reservations & Inventory Policies
    reservation_ttl_seconds: int = Field(default=900, gt=0)
    max_reservation_duration_minutes: int = Field(default=60, gt=0, le=1440)
    max_reservation_extensions: int = Field(default=2, ge=0, le=20)
    expiry_scan_interval_seconds: int = Field(default=30, gt=0)
    expiry_batch_size: int = Field(default=100, gt=0, le=1000)
    reconciliation_interval_seconds: int = Field(default=300, gt=0)
    partial_reservations_enabled: bool = Field(default=False)
    max_bulk_reservation_items: int = Field(default=50, ge=1, le=200)
    default_low_stock_threshold: int = Field(default=10, ge=0)
    idempotency_retention_hours: int = Field(default=72, ge=1, le=720)

    # V3.0 Enterprise Feature Flags (never bypass auth or concurrency locks)
    enable_multi_warehouse: bool = Field(default=True)
    enable_waitlist: bool = Field(default=True)
    enable_procurement: bool = Field(default=True)
    enable_approval_workflows: bool = Field(default=True)
    enable_ai_forecasting: bool = Field(default=True)
    enable_ai_assistant: bool = Field(default=False)
    enable_barcode_scanning: bool = Field(default=True)
    enable_realtime_notifications: bool = Field(default=True)
    enable_advanced_reporting: bool = Field(default=True)
    waitlist_offer_ttl_minutes: int = Field(default=15, ge=1, le=240)
    po_approval_threshold_amount: float = Field(default=1000.0, ge=0.0)
    transfer_approval_threshold_qty: int = Field(default=20, ge=1)
    gemini_api_key: str | None = Field(default=None)
    ai_model_name: str = Field(default="gemini-2.0-flash")
    ai_request_timeout_seconds: int = Field(default=30, ge=2, le=120)
    otel_enabled: bool = Field(default=False)

    # V4.0 Intelligence, Automation, Resilience & Security Feature Flags
    enable_anomaly_detection: bool = Field(default=True)
    enable_stockout_prediction: bool = Field(default=True)
    enable_warehouse_optimization: bool = Field(default=True)
    enable_digital_twin: bool = Field(default=True)
    enable_scenario_simulation: bool = Field(default=True)
    enable_supplier_risk: bool = Field(default=True)
    enable_workflow_automation: bool = Field(default=True)
    enable_budget_management: bool = Field(default=True)
    enable_asset_management: bool = Field(default=True)
    enable_return_management: bool = Field(default=True)
    enable_offline_sync: bool = Field(default=True)
    enable_enterprise_webhooks: bool = Field(default=True)
    enable_mfa: bool = Field(default=True)
    enable_audit_integrity: bool = Field(default=True)
    mfa_encryption_key: str | None = Field(default=None)
    workflow_max_execution_depth: int = Field(default=20, ge=1, le=50)
    webhook_timeout_seconds: int = Field(default=10, ge=1, le=30)
    simulation_max_concurrent_jobs: int = Field(default=2, ge=1, le=10)
    backup_retention_days: int = Field(default=30, ge=1, le=365)

    # Outbox & Caching
    outbox_batch_size: int = Field(default=100, ge=1, le=1000)
    outbox_poll_interval_seconds: int = Field(default=5, ge=1, le=300)
    outbox_max_retries: int = Field(default=5, ge=1, le=50)
    cache_enabled: bool = Field(default=True)
    cache_ttl_seconds: int = Field(default=60, ge=1, le=3600)

    # Locking & Retry Policy
    max_lock_retries: int = Field(default=3, ge=0, le=10)
    retry_base_delay_seconds: float = Field(default=0.05, gt=0.0, le=2.0)

    # Localization & Pagination
    default_language: str = Field(default="en")
    supported_languages: str = Field(default="en,hi,gu")
    default_page_size: int = Field(default=20, ge=1, le=100)
    max_page_size: int = Field(default=100, ge=1, le=500)

    @field_validator("log_level")
    @classmethod
    def validate_log_level(cls, value: str) -> str:
        allowed = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        upper = value.upper()
        if upper not in allowed:
            raise ValueError(f"LOG_LEVEL must be one of {sorted(allowed)}")
        return upper

    @field_validator("jwt_algorithm")
    @classmethod
    def validate_jwt_algorithm(cls, value: str) -> str:
        allowed = {"HS256", "HS384", "HS512"}
        upper = value.upper()
        if upper not in allowed:
            raise ValueError(f"JWT_ALGORITHM must be one of {sorted(allowed)}")
        return upper

    @field_validator("cookie_samesite")
    @classmethod
    def validate_samesite(cls, value: str) -> str:
        lower = value.strip().lower()
        if lower not in {"lax", "strict", "none"}:
            raise ValueError("COOKIE_SAMESITE must be lax, strict, or none")
        return lower

    @field_validator("default_language")
    @classmethod
    def normalize_default_language(cls, value: str) -> str:
        return value.strip().lower()

    @model_validator(mode="after")
    def validate_production_defaults(self) -> Settings:
        if self.app_env.strip().lower() in {"prod", "production"}:
            if self.app_debug:
                raise ValueError("APP_DEBUG must be false in production.")
            lowered_secret = self.jwt_secret_key.lower()
            if any(marker in lowered_secret for marker in _INSECURE_SECRET_MARKERS):
                raise ValueError("JWT_SECRET_KEY must be replaced with a strong random secret.")
            if not self.cookie_secure:
                raise ValueError("COOKIE_SECURE must be true in production.")
        return self

    @property
    def supported_languages_list(self) -> list[str]:
        return [
            item.strip().lower() for item in self.supported_languages.split(",") if item.strip()
        ]

    @property
    def cors_allowed_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_allowed_origins.split(",") if o.strip()]

    @property
    def trusted_proxies_set(self) -> frozenset[str]:
        return frozenset(p.strip() for p in self.trusted_proxies.split(",") if p.strip())


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
