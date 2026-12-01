import hmac
import hashlib
import json
from urllib.parse import parse_qsl

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

import qrcode
from qrcode.constants import ERROR_CORRECT_M
from io import BytesIO

from app import db
from app.config import config

app = FastAPI(title="Theta VPN WebApp")


def validate_init_data(init_data: str) -> dict:
    if not config.webapp_secret:
        raise HTTPException(status_code=500, detail="WEBAPP_SECRET is not configured")
    pairs = dict(parse_qsl(init_data, keep_blank_values=True))
    received_hash = pairs.pop("hash", "")
    if not received_hash:
        raise HTTPException(status_code=401, detail="Missing hash")
    data_check_string = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
    secret_key = hmac.new(b"WebAppData", config.webapp_secret.encode(), hashlib.sha256).digest()
    calculated = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(calculated, received_hash):
        raise HTTPException(status_code=401, detail="Bad signature")
    return json.loads(pairs.get("user", "{}"))


@app.get("/api/profile")
async def profile(request: Request):
    init_data = request.headers.get("X-Init-Data", "")
    tg_user = validate_init_data(init_data)
    telegram_id = int(tg_user["id"])
    sub = await db.get_subscription(telegram_id)
    if not sub or sub["expired"]:
        return {"active": False, "username": tg_user.get("username")}
    return {
        "active": True,
        "username": tg_user.get("username"),
        "plan": sub.get("plan_id"),
        "expires_at": sub.get("expires_at"),
        "config": sub.get("config"),
    }


@app.get("/api/health")
async def health():
    return {"status": "ok"}


@app.get("/api/qr")
async def qr(request: Request, data: str):
    validate_init_data(request.headers.get("X-Init-Data", ""))
    img = qrcode.make(data, error_correction=ERROR_CORRECT_M, box_size=8, border=2)
    buf = BytesIO()
    img.save(buf, format="PNG")
    return Response(content=buf.getvalue(), media_type="image/png")


app.mount("/", StaticFiles(directory="app/webapp/static", html=True), name="static")
