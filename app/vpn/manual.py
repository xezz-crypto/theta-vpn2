import secrets

from app import subpool
from app.config import config
from app.vpn.base import VpnProvider


def sub_url(telegram_id: int) -> str:
    return f"{config.webapp_url.rstrip('/')}/api/sub/{subpool.sub_token(telegram_id)}"


class ManualProvider(VpnProvider):
    """Issues a personal Theta VPN subscription link (2 servers x 2 countries + white lists)."""

    async def create_user(self, telegram_id: int, username: str | None) -> str:
        if not (config.webapp_url and config.webapp_secret):
            return config.manual_config_url
        return sub_url(telegram_id)

    async def revoke_user(self, telegram_id: int) -> None:
        return None


def random_username(telegram_id: int) -> str:
    return f"theta-{telegram_id}-{secrets.token_hex(3)}"
