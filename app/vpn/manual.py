import secrets

from app.config import config
from app.vpn.base import VpnProvider


class ManualProvider(VpnProvider):
    """Hands out a shared link from MANUAL_CONFIG_URL. For testing only."""

    async def create_user(self, telegram_id: int, username: str | None) -> str:
        return config.manual_config_url

    async def revoke_user(self, telegram_id: int) -> None:
        return None


def random_username(telegram_id: int) -> str:
    return f"theta-{telegram_id}-{secrets.token_hex(3)}"
