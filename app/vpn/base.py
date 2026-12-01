from abc import ABC, abstractmethod


class VpnProvider(ABC):
    @abstractmethod
    async def create_user(self, telegram_id: int, username: str | None) -> str:
        """Return a connection link/config string for the user."""

    @abstractmethod
    async def revoke_user(self, telegram_id: int) -> None:
        """Disable the user's access."""
