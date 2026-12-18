"""Application settings loaded from environment variables or .env file."""

import json
from pathlib import Path
from typing import Literal
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Backend configuration populated strictly from environment variables."""

    db_host: str = Field(default="localhost", alias="DB_HOST")
    db_port: int = Field(default=3306, alias="DB_PORT")
    db_user: str = Field(..., alias="DB_USER")
    db_password: str = Field(..., alias="DB_PASSWORD")
    db_name: str = Field(default="aihms_db", alias="DB_NAME")
    cors_origins: str = Field(
        default=(
            "http://localhost:5173,http://127.0.0.1:5173,"
            "http://localhost:5174,http://127.0.0.1:5174,"
            "https://extranet.aihms.co.in"
        ),
        alias="CORS_ORIGINS",
    )
    jwt_secret_key: str = Field(..., alias="JWT_SECRET_KEY", min_length=32)
    jwt_algorithm: str = Field(default="HS256", alias="JWT_ALGORITHM")
    access_token_expire_minutes: int = Field(default=60, alias="ACCESS_TOKEN_EXPIRE_MINUTES")
    remember_me_expire_days: int = Field(default=7, alias="REMEMBER_ME_EXPIRE_DAYS")
    cookie_secure: bool = Field(default=False, alias="COOKIE_SECURE")
    cookie_samesite: Literal["lax", "strict", "none"] | None = Field(
        default=None, alias="COOKIE_SAMESITE"
    )
    initial_admin_email: str | None = Field(default=None, alias="INITIAL_ADMIN_EMAIL")
    initial_admin_password: str | None = Field(default=None, alias="INITIAL_ADMIN_PASSWORD")
    aiosell_base_url: str = Field(
        default="https://live.aiosell.com/api/v2/cm", alias="AIOSELL_BASE_URL"
    )
    aiosell_partner_id: str = Field(default="zthree", alias="AIOSELL_PARTNER_ID")
    aiosell_api_username: str = Field(default="", alias="AIOSELL_API_USERNAME")
    aiosell_api_password: str = Field(default="", alias="AIosell_API_PASSWORD")
    aiosell_hotel_code: str = Field(default="", alias="AIOSELL_HOTEL_CODE")
    aiosell_channels: str = Field(default="", alias="AIOSELL_CHANNELS")
    aiosell_room_map: str = Field(default="{}", alias="AIOSELL_ROOM_MAP")
    aiosell_rateplan_map: str = Field(default="{}", alias="AIOSELL_RATEPLAN_MAP")
    aiosell_timeout_seconds: int = Field(default=20, alias="AIOSELL_TIMEOUT_SECONDS")
    external_api_token: str = Field(default="", alias="EXTERNAL_API_TOKEN")
    smtp_host: str = Field(default="", alias="SMTP_HOST")
    smtp_port: int = Field(default=587, alias="SMTP_PORT")
    smtp_user: str = Field(default="", alias="SMTP_USER")
    smtp_password: str = Field(default="", alias="SMTP_PASSWORD")
    smtp_from: str = Field(default="", alias="SMTP_FROM")
    cloudinary_cloud_name: str = Field(default="", alias="CLOUDINARY_CLOUD_NAME")
    cloudinary_api_key: str = Field(default="", alias="CLOUDINARY_API_KEY")
    cloudinary_api_secret: str = Field(default="", alias="CLOUDINARY_API_SECRET")
    gst_slab_threshold: float = Field(default=7500.0, alias="GST_SLAB_THRESHOLD")
    gst_lower_slab_rate: float = Field(default=5.0, alias="GST_LOWER_SLAB_RATE")
    gst_upper_slab_rate: float = Field(default=18.0, alias="GST_UPPER_SLAB_RATE")

    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    @property
    def cors_origin_list(self) -> list[str]:
        """Return parsed list of allowed CORS origins (never wildcard, always includes production extranet)."""
        origins: list[str] = []
        for raw in self.cors_origins.split(","):
            cleaned = raw.strip().rstrip("/")
            if cleaned and cleaned != "*" and cleaned not in origins:
                origins.append(cleaned)
        prod_origin = "https://extranet.aihms.co.in"
        if prod_origin not in origins:
            origins.append(prod_origin)
        return origins

    @property
    def effective_cookie_samesite(self) -> Literal["lax", "strict", "none"]:
        """Return SameSite policy compatible with COOKIE_SECURE."""
        mode = (self.cookie_samesite or ("none" if self.cookie_secure else "lax")).strip().lower()
        if mode == "none" and not self.cookie_secure:
            return "lax"
        if mode in ("lax", "strict", "none"):
            return mode  # type: ignore[return-value]
        return "none" if self.cookie_secure else "lax"

    @property
    def aiosell_channels_list(self) -> list[str]:
        """Return configured Aiosell channel codes."""
        return [c.strip() for c in self.aiosell_channels.split(",") if c.strip()]

    @property
    def aiosell_missing_fields(self) -> list[str]:
        """List missing required Aiosell credentials/identifiers."""
        missing: list[str] = []
        if not self.aiosell_partner_id.strip():
            missing.append("AIOSELL_PARTNER_ID")
        if not self.aiosell_api_username.strip():
            missing.append("AIOSELL_API_USERNAME")
        if not self.aiosell_api_password.strip():
            missing.append("AIosell_API_PASSWORD")
        if not self.aiosell_hotel_code.strip():
            missing.append("AIOSELL_HOTEL_CODE")
        return missing

    @property
    def aiosell_is_configured(self) -> bool:
        """Return True only when all required Aiosell credentials and hotelCode are set."""
        return len(self.aiosell_missing_fields) == 0

    @staticmethod
    def _parse_code_map(raw_json: str) -> dict[str, str]:
        try:
            parsed = json.loads(raw_json or "{}")
        except json.JSONDecodeError:
            return {}
        if not isinstance(parsed, dict):
            return {}
        return {
            str(k).strip(): str(v).strip()
            for k, v in parsed.items()
            if str(k).strip() and str(v).strip()
        }

    @property
    def aiosell_room_map_dict(self) -> dict[str, str]:
        """Return AIHMS RoomType.code -> Aiosell roomCode mapping."""
        return self._parse_code_map(self.aiosell_room_map)

    @property
    def aiosell_rateplan_map_dict(self) -> dict[str, str]:
        """Return AIHMS RatePlan.code -> Aiosell rateplanCode mapping."""
        return self._parse_code_map(self.aiosell_rateplan_map)


settings = Settings()
