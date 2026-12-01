import os
import json
from dataclasses import dataclass, field


def _admins() -> list[int]:
    raw = os.getenv("ADMIN_IDS", "")
    return [int(x) for x in raw.replace(" ", "").split(",") if x]


def _free_servers() -> list:
    raw = os.getenv("FREE_SERVERS", "")
    if not raw:
        return []
    data = json.loads(raw)
    return data if isinstance(data, list) else []


def _plans() -> dict:
    default = {
        "1m": {"title": "1 месяц", "days": 30, "stars": 99, "price_rub": 129},
        "3m": {"title": "3 месяца", "days": 90, "stars": 249, "price_rub": 325},
        "12m": {"title": "12 месяцев", "days": 365, "stars": 749, "price_rub": 975},
    }
    raw = os.getenv("PLANS", "")
    if not raw:
        return default
    return json.loads(raw)


@dataclass
class Config:
    bot_token: str = os.getenv("BOT_TOKEN", "")
    admin_ids: list[int] = field(default_factory=_admins)
    db_path: str = os.getenv("DB_PATH", "theta.db")

    webapp_url: str = os.getenv("WEBAPP_URL", "")
    webapp_port: int = int(os.getenv("WEBAPP_PORT", "8080"))
    webapp_secret: str = os.getenv("WEBAPP_SECRET", "")

    vpn_provider: str = os.getenv("VPN_PROVIDER", "manual")

    manual_config_url: str = os.getenv("MANUAL_CONFIG_URL", "")

    marzban_url: str = os.getenv("MARZBAN_URL", "")
    marzban_username: str = os.getenv("MARZBAN_USERNAME", "")
    marzban_password: str = os.getenv("MARZBAN_PASSWORD", "")

    outline_api_url: str = os.getenv("OUTLINE_API_URL", "")

    trial_days: int = int(os.getenv("TRIAL_DAYS", "7"))

    ref_days: int = int(os.getenv("REF_DAYS", "7"))
    ref_bonus_percent: int = int(os.getenv("REF_BONUS_PERCENT", "40"))
    stars_shop_url: str = os.getenv("STARS_SHOP_URL", "https://t.me/ShoppingStarsTg_bot")
    support_username: str = os.getenv("SUPPORT_USERNAME", "xezzq")
    refresh_hours: int = int(os.getenv("REFRESH_HOURS", "4"))
    free_servers: list = field(default_factory=_free_servers)

    platega_merchant_id: str = os.getenv("PLATEGA_MERCHANT_ID", "")
    platega_secret: str = os.getenv("PLATEGA_SECRET", "")
    platega_base_url: str = os.getenv("PLATEGA_BASE_URL", "https://app.platega.io")
    platega_card_method: int = int(os.getenv("PLATEGA_CARD_METHOD", "10"))

    plans: dict = field(default_factory=_plans)

    @property
    def platega_enabled(self) -> bool:
        return bool(self.platega_merchant_id and self.platega_secret)

    def validate(self) -> None:
        if not self.bot_token:
            raise RuntimeError("BOT_TOKEN is required")
        if self.vpn_provider not in ("manual", "marzban", "outline"):
            raise RuntimeError("VPN_PROVIDER must be one of: manual, marzban, outline")
        if self.vpn_provider == "manual" and not self.manual_config_url:
            raise RuntimeError("MANUAL_CONFIG_URL is required for VPN_PROVIDER=manual")
        if self.vpn_provider == "marzban" and not (self.marzban_url and self.marzban_username and self.marzban_password):
            raise RuntimeError("MARZBAN_URL / MARZBAN_USERNAME / MARZBAN_PASSWORD are required for VPN_PROVIDER=marzban")
        if self.vpn_provider == "outline" and not self.outline_api_url:
            raise RuntimeError("OUTLINE_API_URL is required for VPN_PROVIDER=outline")


config = Config()
