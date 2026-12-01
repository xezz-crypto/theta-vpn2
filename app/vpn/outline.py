import httpx

from app.config import config
from app.vpn.base import VpnProvider


class OutlineProvider(VpnProvider):
    """Works with an Outline server via its management API."""

    async def create_user(self, telegram_id: int, username: str | None) -> str:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(f"{config.outline_api_url}/access-keys")
            resp.raise_for_status()
            return resp.json()["accessUrl"]

    async def revoke_user(self, telegram_id: int) -> None:
        return None
