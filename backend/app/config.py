import base64
from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from regisse_kit.db_url import to_asyncpg_url


class Settings(BaseSettings):
    """Everything comes from the environment (`.env.platform` on the platform, `.env` locally)."""

    model_config = SettingsConfigDict(env_file=".env", env_prefix="EVA_", extra="ignore")

    env: Literal["dev", "test", "staging", "prod"] = "dev"
    database_url: str = "postgresql+asyncpg://eventafrik:eventafrik@localhost:5441/eventafrik"
    cors_origins: list[str] = []
    allow_test_numbers: bool | None = None  # +49 numbers outside production only

    # Crypto: base64 of 32 random bytes each (or 64 hex characters). Guests' and donors' phone numbers are encrypted at rest.
    field_encryption_key: str
    hash_key: str

    # SSO: tokens of the platform `auth` service are verified locally with its JWKS.
    sso_issuer: str = ""
    sso_jwks_url: str = ""
    sso_audience: str = "eventafrik"
    auth_url: str = ""  # live session check for money actions
    service_key: str = ""
    step_up_seconds: int = 300  # money actions need a password re-proved this recently
    metrics_token: str = ""
    admin_audience_app: str = "admin"

    # Public web app that renders invitations and event pages (links shared on WhatsApp point here).
    public_base_url: str = "http://localhost:3000"

    # Payments. `sandbox` records charges and lets a test endpoint settle them: never in production.
    # `live` needs an aggregator adapter (see services/payments.py) and the webhook secret.
    # `direct` has no third party: the payer sends to the recipient's own Mobile Money number and the recipient confirms (docs/payments.md).
    payment_mode: Literal["sandbox", "live", "direct"] = "sandbox"
    payment_provider: str = "sandbox"
    payment_webhook_secret: str = ""
    contribution_min_xof: int = 100
    contribution_max_xof: int = 5_000_000
    contribution_expiry_hours: int = 24
    contributions_per_ip_hour: int = 10
    withdrawal_min_xof: int = 1_000
    vendor_commission_bps: int = 800  # 8 % of what a client pays a vendor through the platform; cash recorded by the vendor carries none
    deal_max_total_xof: int = 1_000_000_000

    # What eventAfrik charges in `direct` mode, where no commission can be taken from the money. 0 = free. Funerals are always free.
    vendor_monthly_fee_xof: int = Field(default=0, ge=0, le=10_000_000)
    event_fee_xof: int = Field(default=0, ge=0, le=10_000_000)

    # Currencies. EUR/XOF is a fixed peg (655.957, the CFA franc's anchor); USD floats, so its rate is SET HERE by the team and kept current (a wrong USD rate
    # shortchanges or overpays the family): FX_USD_XOF is bounded to catch a typo. Card payments add a surcharge (card_extra_bps) on top of the usual commission.
    fx_eur_xof: float = 655.957
    fx_usd_xof: float = 600.0
    card_extra_bps: int = 300
    card_provider: str = ""  # the card aggregator's name once a live adapter exists; empty = cards only in the sandbox

    # USSD (guests without internet): the operator or aggregator posts each menu step to /v1/ussd/<this secret>. Empty = USSD is off (the route does not exist).
    ussd_secret: str = ""
    ussd_service_code: str = "*384*55#"  # what guests dial: assigned by the operator, shown on invitations
    ussd_sandbox_autosettle: bool = True  # outside production with the sandbox provider: a USSD payment is confirmed at once (stands in for the operator's approval)
    scheduler: bool | None = None

    @field_validator("field_encryption_key", "hash_key")
    @classmethod
    def _key32(cls, v: str) -> str:
        v = v.strip()
        if len(v) == 64 and all(c in "0123456789abcdefABCDEF" for c in v):
            return base64.b64encode(bytes.fromhex(v)).decode()
        if len(base64.b64decode(v)) != 32:
            raise ValueError("must be 32 random bytes (base64) or 64 hex characters")
        return v

    @field_validator("fx_usd_xof")
    @classmethod
    def _usd(cls, v: float) -> float:
        if not (300 <= v <= 1500):
            raise ValueError("fx_usd_xof looks wrong (expected 300 to 1500 FCFA per dollar)")
        return v

    @field_validator("ussd_secret")
    @classmethod
    def _ussd(cls, v: str) -> str:
        if v and len(v) < 24:
            raise ValueError("ussd_secret must be at least 24 characters (it is the only key to the USSD route)")
        return v

    @field_validator("database_url")
    @classmethod
    def _asyncpg(cls, v: str) -> str:
        return to_asyncpg_url(v)

    @model_validator(mode="after")
    def _fail_closed_outside_dev(self) -> "Settings":
        """prod and staging refuse to start on dev defaults or weak secrets (all problems reported at once)."""
        if self.payment_mode == "live" and len(self.payment_webhook_secret) < 32:
            raise ValueError("payment_mode=live needs payment_webhook_secret of at least 32 characters")
        if self.env not in ("prod", "staging"):
            return self
        bad: list[str] = []
        if "eventafrik:eventafrik@" in self.database_url or "localhost" in self.database_url:
            bad.append("database_url still has dev defaults")
        for name in ("field_encryption_key", "hash_key"):
            if len(set(base64.b64decode(getattr(self, name)))) < 8:
                bad.append(f"{name} must be 32 random bytes (this one is repetitive)")
        if self.field_encryption_key == self.hash_key:
            bad.append("hash_key must differ from field_encryption_key")
        if len(self.service_key) < 32:
            bad.append("service_key must be at least 32 characters (add-service-key.sh generates one)")
        if self.metrics_token and len(self.metrics_token) < 32:
            bad.append("metrics_token must be at least 32 characters (or empty to disable /metrics)")
        if not self.sso_jwks_url or not self.sso_issuer:
            bad.append("sso_issuer and sso_jwks_url are required")
        if self.env == "prod":
            if not self.sso_issuer.startswith("https://") or "localhost" in self.sso_issuer:
                bad.append("sso_issuer must be a public https URL")
            if self.allow_test_numbers:
                bad.append("allow_test_numbers must not be on")
            if self.payment_mode == "sandbox":
                bad.append("payment_mode must be live or direct (the sandbox settles fake payments)")
            if not self.public_base_url.startswith("https://"):
                bad.append("public_base_url must be https")
        if bad:
            raise ValueError("unsafe " + self.env + " configuration: " + "; ".join(bad))
        return self

    @property
    def test_numbers(self) -> bool:
        return self.allow_test_numbers if self.allow_test_numbers is not None else self.env != "prod"

    @property
    def scheduler_on(self) -> bool:
        return self.scheduler if self.scheduler is not None else self.env in ("staging", "prod", "dev")

    @property
    def card_enabled(self) -> bool:
        return not self.direct and (self.sandbox_enabled or bool(self.card_provider))

    @property
    def direct(self) -> bool:
        return self.payment_mode == "direct"

    @property
    def sandbox_enabled(self) -> bool:
        return self.payment_mode == "sandbox" and self.env != "prod"


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
