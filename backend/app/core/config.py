import os
import warnings
from typing import Annotated, Any, Literal, Self

from cryptography.fernet import Fernet
from pydantic import (
    AnyUrl,
    BeforeValidator,
    EmailStr,
    Field,
    HttpUrl,
    PostgresDsn,
    computed_field,
    field_validator,
    model_validator,
)
from pydantic_core import MultiHostUrl
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_SECRET_VALUE: str = "changethis"


def parse_cors(v: Any) -> list[str] | str:
    if isinstance(v, str) and not v.startswith("["):
        return [i.strip() for i in v.split(",")]
    elif isinstance(v, list | str):
        return v
    raise ValueError(v)


class Settings(BaseSettings):
    # Load .env file
    model_config = SettingsConfigDict(
        # Use top level .env file (one level above ./backend/)
        env_file="../.env",
        env_ignore_empty=True,
        extra="ignore",
    )

    # ------- Required variables -------

    # Note: database is truly required, while SITE_URL is an override that can be
    # derived on Railway from the frontend service public domain.
    # Note: to display dev friendly message in root route for deployments without env vars set

    # Frontend url override
    SITE_URL: str | None = None

    # DATABASE_URL | POSTGRES_* # truly required

    DATABASE_URL: PostgresDsn | None = None

    # Local / Docker fallback
    POSTGRES_SERVER: str | None = None
    POSTGRES_PORT: int = 5432
    POSTGRES_USER: str | None = None
    POSTGRES_PASSWORD: str | None = None
    POSTGRES_DB: str | None = None

    # ------- Optional variables -------

    # Secrets
    JWT_SECRET_KEY: str = DEFAULT_SECRET_VALUE
    # Fernet key for encrypting integration API keys — generate with: python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
    ENCRYPTION_KEY: str = DEFAULT_SECRET_VALUE
    MCP_OAUTH_AUDIENCE: str | None = None
    OAUTH_ISSUER_URL: str | None = None
    OAUTH_DEFAULT_RESOURCE_URL: str | None = None
    OAUTH_AUTH_CODE_EXPIRE_MINUTES: int = 10
    OAUTH_ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    # The scheduled call pull (`POST /api/v1/internal/calls/pull`). Cloud Scheduler calls
    # it with a Google-signed identity token for this audience (the route's address),
    # sent as this service account. Without both, the route answers 404.
    CALL_PULL_AUDIENCE: str | None = None
    CALL_PULL_INVOKER: str | None = None
    # Assistant feedback (`send_feedback`) is posted to this Notion database with this
    # internal integration's token, shared with that database only. Without both,
    # reports are only stored.
    NOTION_FEEDBACK_TOKEN: str | None = None
    NOTION_FEEDBACK_DATABASE_ID: str | None = None
    # Sign in with Google. Without both, the Google option is not offered.
    GOOGLE_CLIENT_ID: str | None = None
    GOOGLE_CLIENT_SECRET: str | None = None
    # Defaults to <backend public origin>/api/v1/auth/google/callback.
    GOOGLE_REDIRECT_URI: str | None = None
    # Stripe: the agency's subscription. Without the key and the price there is no
    # Billing section. The webhook secret is the endpoint's signing secret (whsec_...).
    STRIPE_SECRET_KEY: str | None = None
    STRIPE_PRICE_ID: str | None = None
    STRIPE_WEBHOOK_SECRET: str | None = None
    # Checkout adds tax through Stripe Tax. It needs the head office address and tax
    # registrations entered in Stripe; without them Stripe refuses to start Checkout.
    STRIPE_AUTOMATIC_TAX: bool = True
    # Where "Talk to us about volume pricing" on Billing leads. Without it the line
    # is not shown.
    SALES_CONTACT_URL: str | None = None
    # Slack: an agency Admin connects Slack so alerts can go to its channels. Without
    # both, Slack is shown nowhere. The app's redirect URL is `slack_redirect_uri`.
    SLACK_CLIENT_ID: str | None = None
    SLACK_CLIENT_SECRET: str | None = None
    OAUTH_ALLOWED_REDIRECT_URIS: str = (
        "https://claude.ai/api/mcp/auth_callback,"
        "https://claude.com/api/mcp/auth_callback"
    )

    @field_validator("ENCRYPTION_KEY")
    @classmethod
    def _encryption_key_must_be_valid_fernet_when_set(cls, v: str) -> str:
        """Reject malformed keys early; placeholder ``changethis`` skips check (warn-only)."""
        if v == DEFAULT_SECRET_VALUE:
            return v
        try:
            Fernet(v.encode())
        except (ValueError, TypeError) as exc:
            msg = (
                "ENCRYPTION_KEY must be a valid Fernet key (url-safe base64 encoding "
                "of 32 bytes). Generate one with: "
                'python -c "from cryptography.fernet import Fernet; '
                'print(Fernet.generate_key().decode())"'
            )
            raise ValueError(msg) from exc
        return v

    ENVIRONMENT: Literal["local", "staging", "production"] = "local"

    # Addresses users supply for their own systems (an n8n instance) must be https and
    # public. Turn this on only for a self-hosted Connexity or local development.
    ALLOW_PRIVATE_INTEGRATION_URLS: bool = False

    # A backend keeps its execution history for a while only. Calls older than this are
    # not looked up on their own; they would find nothing.
    EXECUTION_LOOKUP_MAX_AGE_DAYS: int = 30

    API_V1_STR: str = "/api/v1"
    AUTH_COOKIE: str = "auth_cookie"
    # Cookie expiration and JWT expiration match
    # 24 hours * 7 days = 168 hours
    ACCESS_TOKEN_EXPIRE_HOURS: int = 24 * 7

    BACKEND_CORS_ORIGINS: Annotated[
        list[AnyUrl] | str, BeforeValidator(parse_cors)
    ] = []

    PROJECT_NAME: str = "connexity"

    # Limits on one request to the ingest endpoint
    INGEST_MAX_BODY_BYTES: int = 5_000_000
    INGEST_MAX_EVENTS: int = 5_000
    SENTRY_DSN: HttpUrl | None = None

    EMAIL_TEST_USER: EmailStr = "test@example.com"

    # Seeded by app/initial_data.py (run from prestart.sh) when both are set
    FIRST_SUPERUSER: EmailStr | None = None
    FIRST_SUPERUSER_PASSWORD: str | None = None

    SMTP_TLS: bool = True
    SMTP_SSL: bool = False
    SMTP_PORT: int = 587
    SMTP_HOST: str | None = None
    SMTP_USER: str | None = None
    SMTP_PASSWORD: str | None = None
    EMAILS_FROM_EMAIL: EmailStr | None = None
    EMAILS_FROM_NAME: str | None = None

    # LLM — shared across generator, judge, simulator, etc.
    OPENAI_API_KEY: str | None = None
    ANTHROPIC_API_KEY: str | None = None
    # An Anthropic Admin API key: reads the organisation's cost and usage reports,
    # to compare with the cost Connexity recorded. Unset, nothing is read.
    ANTHROPIC_ADMIN_KEY: str | None = None
    LLM_DEFAULT_MODEL: str = Field(
        default="gpt-4.1",
        description="Provider-local default when LLM_DEFAULT_MODEL env is unset",
    )
    LLM_DEFAULT_PROVIDER: str = Field(
        default="openai",
        description="LiteLLM provider key when LLM_DEFAULT_PROVIDER env is unset",
    )
    LLM_RETRY_MAX_ATTEMPTS: int = 5
    LLM_RETRY_MIN_WAIT_SECONDS: float = 1.0
    LLM_RETRY_MAX_WAIT_SECONDS: float = 60.0

    # TypeSafe AI's Jev, a decision model (`app/services/jev.py`). Connexity's own key.
    TYPESAFE_API_KEY: str | None = None
    # Pinned: a moving alias such as jev-latest would change answers without notice.
    JEV_MODEL: str = "jev-1.14.0"
    JEV_BASE_URL: str = "https://api.typesafe.ai"
    JEV_TIMEOUT_SECONDS: float = 30.0
    JEV_USD_PER_MILLION_INPUT: float = 0.042
    JEV_RETRY_MAX_ATTEMPTS: int = 4
    JEV_RETRY_MIN_WAIT_SECONDS: float = 1.0
    JEV_RETRY_MAX_WAIT_SECONDS: float = 20.0

    # Model checks (classifiers and judges), for the whole product. An internal safety
    # measure (Dmytro, 2026-11-17): when today's spend (UTC) reaches the cap, model
    # checks wait until tomorrow.
    MODEL_CHECKS_DAILY_BUDGET_USD: float = 1.0
    # A model check whose model call failed this many times on a call is recorded as
    # broke on it.
    MODEL_CHECK_MAX_ATTEMPTS: int = 3
    # Model calls asked about at once in one model-check pass.
    MODEL_CHECK_CONCURRENCY: int = 4
    # The LLM step of the spec check (105.16): it confirms classifier flags and judges
    # "LLM only" rules, one rule per request. Start with the smaller model (Dmytro,
    # 2026-11-27); changing it judges new calls only.
    SPEC_LLM_MODEL: str = "claude-haiku-5-5"
    SPEC_LLM_PROVIDER: str = "anthropic"

    # The simulated caller and the judge of a run of scenarios, on Connexity's own
    # Anthropic key (Dmytro, 2026-11-18: Claude, the model the judge checks use).
    SIMULATION_MODEL: str = "claude-haiku-5-5"
    SIMULATION_PROVIDER: str = "anthropic"
    # Simulated calls a run makes at once (Dmytro, 2026-11-20). How far it can go is
    # set by the platform's and the simulation model's rate limits.
    SIMULATION_CONCURRENCY: int = Field(default=25, ge=1, le=200)
    # Playground requests per Retell connection waiting for an answer at once, across
    # every run, workspace and backend instance (Dmytro, 2026-12-09).
    RETELL_PLAYGROUND_OPEN: int = Field(default=5, ge=1, le=100)

    # Judge-specific
    JUDGE_MAX_TOKENS: int = 4096

    # ------- Computed properties -------

    @computed_field  # type: ignore[prop-decorator]
    @property
    def all_cors_origins(self) -> list[str]:
        origins = [str(origin).rstrip("/") for origin in self.BACKEND_CORS_ORIGINS]
        if self.public_site_url:
            origins.append(self.public_site_url)
        return origins

    @computed_field  # type: ignore[prop-decorator]
    @property
    def public_site_url(self) -> str | None:
        if self.SITE_URL:
            return self.SITE_URL.rstrip("/")

        railway_frontend_host = os.environ.get("RAILWAY_SERVICE_CONNEXITY_FE_URL")
        if railway_frontend_host and railway_frontend_host.strip():
            return f"https://{railway_frontend_host.strip().rstrip('/')}"

        return None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def SQLALCHEMY_DATABASE_URI(self) -> PostgresDsn | None:
        # 1. DATABASE_URL (e.g. Neon)
        if self.DATABASE_URL:
            database_url = str(self.DATABASE_URL)
            # Force SQLAlchemy to use psycopg v3 (Neon provides postgresql:// by default)
            if database_url.startswith("postgresql://"):
                database_url = database_url.replace(
                    "postgresql://", "postgresql+psycopg://"
                )
            return PostgresDsn(database_url)

        # 2. POSTGRES_* (local development, Docker)
        if all(
            [
                self.POSTGRES_SERVER,
                self.POSTGRES_USER,
                self.POSTGRES_PASSWORD,
                self.POSTGRES_DB,
            ]
        ):
            return MultiHostUrl.build(
                scheme="postgresql+psycopg",
                username=self.POSTGRES_USER,
                password=self.POSTGRES_PASSWORD,
                host=self.POSTGRES_SERVER,
                port=self.POSTGRES_PORT,
                path=self.POSTGRES_DB,
            )

        return None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def emails_enabled(self) -> bool:
        return bool(self.SMTP_HOST and self.EMAILS_FROM_EMAIL)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def password_reset_enabled(self) -> bool:
        """A reset needs an email sent and a link back to the web app."""
        return bool(self.emails_enabled and self.public_site_url)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def billing_enabled(self) -> bool:
        """Paying needs Stripe's key and the subscription's price."""
        return bool(
            self.STRIPE_SECRET_KEY
            and self.STRIPE_SECRET_KEY.strip()
            and self.STRIPE_PRICE_ID
            and self.STRIPE_PRICE_ID.strip()
        )

    @computed_field  # type: ignore[prop-decorator]
    @property
    def slack_enabled(self) -> bool:
        return bool(
            self.SLACK_CLIENT_ID
            and self.SLACK_CLIENT_ID.strip()
            and self.SLACK_CLIENT_SECRET
            and self.SLACK_CLIENT_SECRET.strip()
        )

    @computed_field  # type: ignore[prop-decorator]
    @property
    def slack_redirect_uri(self) -> str:
        return f"{self.oauth_issuer_url}{self.API_V1_STR}/slack/callback"

    @computed_field  # type: ignore[prop-decorator]
    @property
    def google_enabled(self) -> bool:
        return bool(
            self.GOOGLE_CLIENT_ID
            and self.GOOGLE_CLIENT_ID.strip()
            and self.GOOGLE_CLIENT_SECRET
            and self.GOOGLE_CLIENT_SECRET.strip()
        )

    @computed_field  # type: ignore[prop-decorator]
    @property
    def google_redirect_uri(self) -> str:
        if self.GOOGLE_REDIRECT_URI and self.GOOGLE_REDIRECT_URI.strip():
            return self.GOOGLE_REDIRECT_URI.strip()
        return f"{self.oauth_issuer_url}{self.API_V1_STR}/auth/google/callback"

    @computed_field  # type: ignore[prop-decorator]
    @property
    def oauth_issuer_url(self) -> str:
        if self.OAUTH_ISSUER_URL and self.OAUTH_ISSUER_URL.strip():
            return self.OAUTH_ISSUER_URL.strip().rstrip("/")

        railway_public_domain = os.environ.get("RAILWAY_PUBLIC_DOMAIN")
        if railway_public_domain and railway_public_domain.strip():
            return f"https://{railway_public_domain.strip().rstrip('/')}"

        return "http://localhost:8000"

    @computed_field  # type: ignore[prop-decorator]
    @property
    def oauth_allowed_redirect_uris(self) -> list[str]:
        return [
            uri.strip()
            for uri in self.OAUTH_ALLOWED_REDIRECT_URIS.split(",")
            if uri.strip()
        ]

    @computed_field  # type: ignore[prop-decorator]
    @property
    def oauth_default_resource_url(self) -> str | None:
        configured = self.OAUTH_DEFAULT_RESOURCE_URL or self.MCP_OAUTH_AUDIENCE
        if configured and configured.strip():
            return configured.strip().rstrip("/")
        return None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def default_llm_id(self) -> str:
        """Full LiteLLM routing id (e.g. openai/gpt-4.1)."""
        from app.services.llm import resolve_litellm_model

        return resolve_litellm_model(
            self.LLM_DEFAULT_MODEL, self.LLM_DEFAULT_PROVIDER or None
        )

    # ------- Validators -------

    @model_validator(mode="after")
    def _set_default_emails_from(self) -> Self:
        if not self.EMAILS_FROM_NAME:
            self.EMAILS_FROM_NAME = self.PROJECT_NAME
        return self

    # Must run at end
    @model_validator(mode="after")
    def _normalize_llm_defaults_from_env(self) -> Self:
        """Treat empty strings from env overrides as missing defaults."""
        if not (self.LLM_DEFAULT_MODEL or "").strip():
            self.LLM_DEFAULT_MODEL = "gpt-4.1"
        if not (self.LLM_DEFAULT_PROVIDER or "").strip():
            self.LLM_DEFAULT_PROVIDER = "openai"
        return self

    # Must run at end
    @model_validator(mode="after")
    def _enforce_non_default_secrets(self) -> Self:
        # required vars
        self._check_default_secret("JWT_SECRET_KEY", self.JWT_SECRET_KEY)
        self._check_default_secret("ENCRYPTION_KEY", self.ENCRYPTION_KEY)
        # conditional required vars
        if self.POSTGRES_PASSWORD:
            self._check_default_secret("POSTGRES_PASSWORD", self.POSTGRES_PASSWORD)

        return self

    # ------- Utilities -------

    def _check_default_secret(self, var_name: str, value: str | None) -> None:
        if value == DEFAULT_SECRET_VALUE:
            message = (
                f"The value of {var_name} is {DEFAULT_SECRET_VALUE}, "
                "for security, please change it, at least for deployments."
            )
            # prevent exceptions for deployments without secrets set
            warnings.warn(message, stacklevel=1)


settings = Settings()
