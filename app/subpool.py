import hashlib
import hmac
import random
import re
import time
from urllib.parse import unquote

import httpx

from app.config import config

CDN = "https://cdn.jsdelivr.net/gh/igareck/vpn-configs-for-russia@main"
BLACK_LIST = f"{CDN}/BLACK_VLESS_RUS_mobile.txt"
WHITE_LIST = f"{CDN}/Vless-Reality-White-Lists-Rus-Mobile.txt"

CONFIG_PREFIXES = ("vless://", "vmess://", "trojan://", "ss://")

_servers_per_country = 2
_white_count = 4
_CACHE_TTL = 600

_cache: dict = {"ts": 0.0, "black": {}, "white": []}


def sub_token(telegram_id: int) -> str:
    sig = hmac.new(
        config.webapp_secret.encode(), f"sub:{telegram_id}".encode(), hashlib.sha256
    ).hexdigest()[:16]
    return f"{telegram_id}-{sig}"


def _country_of(line: str) -> str:
    frag = line.split("#", 1)[1] if "#" in line else ""
    text = unquote(frag)
    m = re.search(r"[A-Za-z]{3,}(?:\s[A-Za-z]{3,})?", text)
    if not m:
        return "Other"
    return m.group(0).strip()


async def _load() -> tuple[dict, list]:
    now = time.time()
    if _cache["black"] or _cache["white"]:
        if now - _cache["ts"] < _CACHE_TTL:
            return _cache["black"], _cache["white"]
    black: dict = {}
    white: list = []
    async with httpx.AsyncClient(timeout=20, follow_redirects=True) as client:
        for url, bucket in ((BLACK_LIST, "black"), (WHITE_LIST, "white")):
            try:
                resp = await client.get(url)
                resp.raise_for_status()
                for line in resp.text.splitlines():
                    line = line.strip()
                    if not line.startswith(CONFIG_PREFIXES):
                        continue
                    if bucket == "white":
                        white.append(line)
                    else:
                        black.setdefault(_country_of(line), []).append(line)
            except Exception:
                continue
    if black or white:
        _cache.update(ts=now, black=black, white=white)
        return black, white
    return _cache["black"], _cache["white"]


async def pick() -> list[str]:
    black, white = await _load()
    picked: list[str] = []
    countries = [c for c in black if len(black[c]) >= _servers_per_country]
    if len(countries) >= 2:
        chosen = random.sample(countries, 2)
        for c in chosen:
            picked.extend(random.sample(black[c], _servers_per_country))
    else:
        all_black = [l for lines in black.values() for l in lines]
        if all_black:
            picked.extend(random.sample(all_black, min(4, len(all_black))))
    if white:
        picked.extend(random.sample(white, min(_white_count, len(white))))
    return picked
