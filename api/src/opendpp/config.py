from decimal import Decimal
from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = Field(
        default="postgresql+asyncpg://opendpp:opendpp@localhost:5432/opendpp",
        description="Async SQLAlchemy DSN. Override via DATABASE_URL.",
    )
    app_name: str = "OriginWeave"
    debug: bool = False
    session_cookie_secure: bool = False
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password_file: str = ""
    smtp_from: str = "OriginWeave <accounts@localhost>"
    smtp_starttls: bool = True
    smtp_ssl: bool = False
    email_delivery_mode: str = "inline"
    email_test_mode: bool = False
    email_global_requests_per_hour: int = Field(default=100, ge=1)
    email_global_requests_per_day: int = Field(default=500, ge=1)
    email_max_delivery_attempts: int = Field(default=5, ge=1, le=10)
    auth_code_secret_file: str = ""
    signer_url: str = "http://signer:8001"
    signer_token_file: str = "/run/secrets/signer_token"
    schema_path: Path = Field(
        default=Path(__file__).resolve().parents[3] / "schemas" / "textile-dpp.v1.json",
        description="Filesystem path to the textile DPP JSON Schema.",
    )
    cors_origins: list[str] = Field(
        default=[
            "http://localhost:3130",
            "http://127.0.0.1:3130",
            "http://localhost:3030",
            "http://127.0.0.1:3030",
            "http://localhost:3000",
        ],
        description="Origins allowed by CORS — defaults to the Next.js dev server.",
    )
    qr_public_base_url: str | None = Field(
        default=None,
        description="Public passport viewer URL to encode in QR codes. Defaults to the API request origin.",
    )

    # --- LLM layer --------------------------------------------------------
    llm_provider: str = Field(
        default="anthropic",
        description="ChatProvider: 'deepseek', 'anthropic' or explicit 'mock'. Real mode requires credentials and a budget.",
    )
    anthropic_api_key: str | None = Field(
        default=None,
        description="Anthropic API key. Set via ANTHROPIC_API_KEY env var; never committed.",
    )
    anthropic_api_key_file: Path | None = None
    deepseek_api_key_file: Path | None = None
    deepseek_model: str = "deepseek-flash"
    anthropic_model: str = Field(
        default="claude-sonnet-4-6",
        description="Default Anthropic model id.",
    )
    llm_max_output_tokens: int = Field(default=1024, ge=1, le=4096)
    ai_max_body_bytes: int = Field(default=65536, ge=1024, le=1048576)
    ai_max_source_bytes: int = Field(default=32768, ge=1024, le=262144)
    ai_ip_requests_per_minute: int = Field(default=20, ge=1)
    ai_ip_requests_per_day: int = Field(default=200, ge=1)
    ai_user_requests_per_minute: int = Field(default=60, ge=1)
    ai_user_requests_per_day: int = Field(default=1000, ge=1)
    ai_global_requests_per_minute: int = Field(default=300, ge=1)
    ai_global_requests_per_day: int = Field(default=10000, ge=1)
    ai_daily_token_budget: int = Field(default=100000, ge=0)
    ai_daily_budget_microusd: int | None = Field(default=None, ge=0)
    ai_input_usd_per_million_tokens: Decimal | None = Field(default=None, ge=0)
    ai_output_usd_per_million_tokens: Decimal | None = Field(default=None, ge=0)
    ai_global_concurrency: int = Field(default=4, ge=1, le=100)
    ai_actor_concurrency: int = Field(default=1, ge=1, le=10)
    ai_execution_timeout_seconds: int = Field(default=45, ge=5, le=120)

    # --- Anchor layer (Phase 5) -------------------------------------------
    anchor_max_gas_price_wei: int = Field(default=0, ge=0)
    anchor_max_transaction_fee_wei: int = Field(default=0, ge=0)
    anchor_daily_transaction_limit: int = Field(default=0, ge=0)
    anchor_daily_fee_budget_wei: int = Field(default=0, ge=0)
    anchor_min_balance_wei: int = Field(default=0, ge=0)
    anchor_local_fee_exemption: bool = False
    anchor_expected_chain_id: int = Field(default=0, ge=0)
    anchor_rpc_url_file: Path | None = None
    anchor_rpc_url: str = Field(
        default="http://hardhat:8545",
        description="JSON-RPC URL for the chain to anchor snapshot hashes on.",
    )
    anchor_private_key: str | None = Field(
        default=None,
        description="Private key used to sign anchor transactions. Required for anchoring.",
    )
    anchor_private_key_file: str | None = None
    anchor_contract_address: str | None = Field(
        default=None,
        description="Address of the deployed OpenDPPAnchor contract. Falls back to the deployment artifact.",
    )
    anchor_chain_label: str = Field(
        default="localhost",
        description="Human-readable chain label used in stored proofs and UI.",
    )
    anchor_explorer_tx_template: str = Field(
        default="",
        description="URL template for the chain explorer. `{tx}` is replaced with the tx hash.",
    )
    anchor_deployment_path: Path = Field(
        default=Path("/contracts/deployments/localhost.json"),
        description="Filesystem path to the Hardhat deployment artifact (used when address isn't set in env).",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()


def configured_anthropic_key(settings: Settings) -> str | None:
    if settings.anthropic_api_key_file:
        try:
            return settings.anthropic_api_key_file.read_text().strip() or None
        except (OSError, UnicodeError):
            return None
    return settings.anthropic_api_key


def configured_deepseek_key(settings: Settings) -> str | None:
    if settings.deepseek_api_key_file:
        try:
            return settings.deepseek_api_key_file.read_text().strip() or None
        except (OSError, UnicodeError):
            return None
    return None


def configured_ai_key(settings: Settings) -> str | None:
    if settings.llm_provider == "deepseek":
        return configured_deepseek_key(settings)
    if settings.llm_provider == "anthropic":
        return configured_anthropic_key(settings)
    return None


def configured_ai_model(settings: Settings) -> str:
    if settings.llm_provider == "deepseek":
        return settings.deepseek_model
    return settings.anthropic_model if settings.llm_provider == "anthropic" else "mock"
