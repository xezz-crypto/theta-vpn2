from app.config import config
from app.vpn.base import VpnProvider
from app.vpn.manual import ManualProvider
from app.vpn.marzban import MarzbanProvider
from app.vpn.outline import OutlineProvider


def get_provider() -> VpnProvider:
    if config.vpn_provider == "marzban":
        return MarzbanProvider()
    if config.vpn_provider == "outline":
        return OutlineProvider()
    return ManualProvider()


provider: VpnProvider | None = None


def setup_provider() -> VpnProvider:
    global provider
    provider = get_provider()
    return provider
