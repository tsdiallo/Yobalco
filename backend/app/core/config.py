from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # App
    app_env: str = "development"
    app_name: str = "YobalCo API"
    app_version: str = "1.0.0"
    app_secret_key: str = "changeme"
    debug: bool = False
    allowed_origins: list[str] = ["http://localhost:3000"]

    # Database
    database_url: str = "postgresql+asyncpg://yobalco:yobalco_pass@localhost:5432/yobalco_db"
    db_pool_size: int = 20
    db_max_overflow: int = 10

    # Redis
    redis_url: str = "redis://localhost:6379/0"
    redis_cache_url: str = "redis://localhost:6379/1"

    # JWT
    jwt_secret_key: str = "changeme"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 30

    # Encryption
    encryption_key: str = "changeme-32-bytes-encryption-key!"

    # Firebase
    firebase_project_id: str = ""
    firebase_service_account_json: str = "./firebase-service-account.json"

    # S3 / MinIO
    s3_endpoint_url: str = "http://localhost:9000"
    s3_access_key: str = "minioadmin"
    s3_secret_key: str = "minioadmin"
    s3_bucket_name: str = "yobalco-dev"
    s3_region: str = "us-east-1"

    # OSRM
    osrm_base_url: str = "http://localhost:5000"

    # PayDunya
    paydunya_master_key: str = ""
    paydunya_private_key: str = ""
    paydunya_token: str = ""
    paydunya_store_name: str = "YobalCo"
    paydunya_base_url: str = "https://app.paydunya.com/sandbox-api/v1"

    # Wave
    wave_api_key: str = ""
    wave_merchant_id: str = ""
    wave_webhook_secret: str = ""
    wave_base_url: str = "https://api.wave.com/v1"

    # Orange Money
    orange_money_client_id: str = ""
    orange_money_client_secret: str = ""
    orange_money_merchant_key: str = ""
    orange_money_base_url: str = "https://api.orange.com/orange-money-webpay/sn/v1"

    # SMS
    sms_provider: str = "termii"
    sms_api_key: str = ""
    sms_sender_id: str = "YobalCo"

    # Ollama
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2:3b"
    support_faq_path: str = "./data/faq.json"

    # OTP
    otp_expire_minutes: int = 5
    otp_max_attempts: int = 3
    otp_resend_delay_seconds: int = 60

    # Platform fees
    platform_fee_vtc: int = 15
    platform_fee_delivery: int = 20
    platform_fee_carpool: int = 10

    # Locale
    default_city: str = "Dakar"
    default_country: str = "SN"
    default_timezone: str = "Africa/Dakar"
    default_currency: str = "XOF"

    # Anti-fraud
    max_active_accounts_per_device: int = 1
    gps_spoof_detection: bool = True
    anomaly_score_threshold: float = 0.8


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
