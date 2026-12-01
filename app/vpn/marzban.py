import httpx

from app.config import config
from app.vpn.base import VpnProvider
from app.vpn.manual import random_username


class MarzbanProvider(VpnProvider):
    """Works with a Marzban panel (https://github.com/Gozargah/Marzban)."""

    def __init__(self) -> None:
        self._token: str | None = None

    async def _auth(self, client: httpx.AsyncClient) -> str:
        if self._token:
            return self._token
        resp = await client.post(
            f"{config.marzban_url}/api/admin/token",
            data={"username": config.marzban_username, "password": config.marzban_password},
        )
        resp.raise_for_status()
        self._token = resp.json()["access_token"]
        return self._token

    async def create_user(self, telegram_id: int, username: str | None) -> str:
        async with httpx.AsyncClient(timeout=15) as client:
            token = await self._auth(client)
            resp = await client.post(
                f"{config.marzban_url}/api/user",
                headers={"Authorization": f"Bearer {token}"},
                json={
                    "username": username or random_username(telegram_id),
                    "proxies": {"vless": {"flow": ""}},
                    "data_limit": 0,
                    "expire": 0,
                },
            )
            if resp.status_code == 400:
                existing = await client.get(
                    f"{config.marzban_url}/api/user/{username or random_username(telegram_id)}",
                    headers={"Authorization": f"Bearer {token}"},
                )
                if existing.status_code == 200:
                    return existing.json()["subscription_url"]
            resp.raise_for_status()
            return resp.json()["subscription_url"]

    async def revoke_user(self, telegram_id: int) -> None:
        return None
