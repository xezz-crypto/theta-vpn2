import asyncio
import hmac
import hashlib
import json
from contextlib import asynccontextmanager
from urllib.parse import parse_qsl

from aiogram import Bot
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

import qrcode
from qrcode.constants import ERROR_CORRECT_M
from io import BytesIO

from app import db, vpn, platega, billing, subpool
from app.config import config


@asynccontextmanager
async def lifespan(app: FastAPI):
    await db.init_db()
    vpn.setup_provider()
    refresher_task = asyncio.create_task(subpool.refresher())
    bot = Bot(token=config.bot_token)
    try:
        me = await bot.get_me()
        app.state.bot_username = me.username
    except Exception:
        app.state.bot_username = ""
    finally:
        await bot.session.close()
    yield
    refresher_task.cancel()


app = FastAPI(title="Theta VPN WebApp", lifespan=lifespan)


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
    user_row = await db.get_user(telegram_id)
    referrals = await db.list_referrals(telegram_id)
    bot_username = getattr(request.app.state, "bot_username", "")
    ref_link = f"https://t.me/{bot_username}?start=ref{telegram_id}" if bot_username else ""
    plans = [
        {"id": pid, "title": p.get("title"), "stars": p.get("stars"), "price_rub": p.get("price_rub")}
        for pid, p in config.plans.items()
    ]
    data = {
        "username": tg_user.get("username"),
        "plans": plans,
        "platega": config.platega_enabled,
        "stars_shop": config.stars_shop_url,
        "support": config.support_username,
        "trial": {"days": config.trial_days, "used": await db.trial_used(telegram_id)},
        "referral": {
            "link": ref_link,
            "bonus": float(user_row.get("bonus_balance") or 0) if user_row else 0.0,
            "count": len(referrals),
            "paid": sum(1 for r in referrals if r["paid"]),
        },
    }
    if not sub or sub["expired"]:
        data["active"] = False
        return data
    data.update(
        active=True,
        plan=sub.get("plan_id"),
        expires_at=sub.get("expires_at"),
        config=sub.get("config"),
    )
    return data


@app.post("/api/trial")
async def api_trial(request: Request):
    tg_user = validate_init_data(request.headers.get("X-Init-Data", ""))
    telegram_id = int(tg_user["id"])
    if config.trial_days <= 0:
        raise HTTPException(status_code=400, detail="Trial disabled")
    if await db.trial_used(telegram_id):
        raise HTTPException(status_code=400, detail="Trial already used")
    sub = await db.get_subscription(telegram_id)
    if sub and not sub["expired"]:
        raise HTTPException(status_code=400, detail="Subscription already active")
    await db.upsert_user(telegram_id, tg_user.get("username"))
    await db.mark_trial_used(telegram_id)
    config_value = await billing.ensure_config(telegram_id, tg_user.get("username"))
    if not config_value:
        raise HTTPException(status_code=502, detail="Failed to issue config")
    expires_at = await db.activate_subscription(telegram_id, "trial", config.trial_days, config_value)
    return {"ok": True, "expires_at": expires_at, "config": config_value}


@app.post("/api/pay/card")
async def pay_card(request: Request):
    tg_user = validate_init_data(request.headers.get("X-Init-Data", ""))
    telegram_id = int(tg_user["id"])
    body = await request.json()
    plan_id = str(body.get("plan_id", ""))
    plan = config.plans.get(plan_id)
    if not plan or not plan.get("price_rub"):
        raise HTTPException(status_code=400, detail="Unknown plan")
    if not config.platega_enabled:
        raise HTTPException(status_code=400, detail="Card payments not configured")
    try:
        data = await platega.create_transaction(
            amount=float(plan["price_rub"]),
            description=f"Theta VPN \u2014 {plan['title']}",
            return_url=config.webapp_url or "https://t.me",
            failed_url=config.webapp_url or "https://t.me",
            payload=plan_id,
        )
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Platega error: {e!r}")
    transaction_id = data.get("transactionId")
    redirect = data.get("redirect")
    if not transaction_id or not redirect:
        raise HTTPException(status_code=502, detail="Platega returned no redirect")
    await db.create_pending_payment(transaction_id, telegram_id, plan_id, float(plan["price_rub"]))
    return {"redirect": redirect, "transaction_id": transaction_id}


@app.get("/api/health")
async def health():
    return {"status": "ok"}


@app.get("/api/sub/{token}")
async def personal_sub(token: str):
    if not config.webapp_secret:
        raise HTTPException(status_code=500, detail="WEBAPP_SECRET is not configured")
    tid_raw, _, sig = token.partition("-")
    if not tid_raw.isdigit() or not hmac.compare_digest(subpool.sub_token(int(tid_raw)), token):
        raise HTTPException(status_code=403, detail="Bad token")
    telegram_id = int(tid_raw)
    sub = await db.get_subscription(telegram_id)
    if not sub or sub.get("expired"):
        raise HTTPException(status_code=403, detail="Subscription inactive")
    picked = await subpool.pick()
    if not picked:
        raise HTTPException(status_code=502, detail="No servers available")
    body = "\n".join(
        [
            "# profile-title: Theta VPN",
            "# profile-update-interval: 1",
            f"# Telegram ID: {telegram_id}",
            *picked,
        ]
    )
    return Response(content=body, media_type="text/plain; charset=utf-8")


@app.get("/connect")
async def connect_page(url: str = ""):
    if not url.startswith(("happ://", "incy://", "vless://", "hiddify://", "streisand://")):
        raise HTTPException(status_code=400, detail="Unsupported scheme")
    safe_url = json.dumps(url)
    html = (
        "<!doctype html><html><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width,initial-scale=1'>"
        "<title>Theta VPN</title></head>"
        "<body style='background:#0e1116;color:#e8ebf2;font-family:sans-serif;display:flex;"
        "align-items:center;justify-content:center;height:100vh;text-align:center;padding:20px'>"
        "<div><p style='font-size:18px'>\u041e\u0442\u043a\u0440\u044b\u0432\u0430\u044e \u043f\u0440\u0438\u043b\u043e\u0436\u0435\u043d\u0438\u0435…</p>"
        "<p id='err' style='display:none;color:#8b94a7;font-size:14px'>"
        "\u0415\u0441\u043b\u0438 \u043d\u0438\u0447\u0435\u0433\u043e \u043d\u0435 \u043f\u0440\u043e\u0438\u0437\u043e\u0448\u043b\u043e \u2014 "
        "\u0443\u0441\u0442\u0430\u043d\u043e\u0432\u0438 \u043f\u0440\u0438\u043b\u043e\u0436\u0435\u043d\u0438\u0435 (Happ / INCY) "
        "\u0438 \u043d\u0430\u0436\u043c\u0438 \u043a\u043d\u043e\u043f\u043a\u0443 \u0435\u0449\u0451 \u0440\u0430\u0437.</p></div>"
        "<script>"
        f"var u = {safe_url};"
        "window.location.href = u;"
        "setTimeout(function(){document.getElementById('err').style.display='block';}, 2500);"
        "</script></body></html>"
    )
    return Response(content=html, media_type="text/html")


@app.post("/api/platega/webhook")
async def platega_webhook(request: Request):
    if not config.platega_enabled:
        raise HTTPException(status_code=503, detail="Platega is not configured")
    merchant = request.headers.get("X-MerchantId", "")
    secret = request.headers.get("X-Secret", "")
    if not (
        hmac.compare_digest(merchant, config.platega_merchant_id)
        and hmac.compare_digest(secret, config.platega_secret)
    ):
        raise HTTPException(status_code=403, detail="Bad credentials")

    body = await request.json()
    transaction_id = body.get("id")
    status = body.get("status")
    if not transaction_id:
        return {"ok": True}

    pending = await db.get_pending_payment(transaction_id)
    if not pending:
        return {"ok": True}

    if status == platega.STATUS_CONFIRMED:
        updated = await db.set_pending_status(transaction_id, platega.STATUS_CONFIRMED)
        if updated:
            plan_id = pending["plan_id"]
            expires_at = await billing.fulfill_payment(pending["telegram_id"], plan_id)
            if expires_at:
                await billing.notify_payment_success(pending["telegram_id"], plan_id, expires_at)
    elif status == platega.STATUS_CANCELED:
        await db.set_pending_status(transaction_id, platega.STATUS_CANCELED)
    return {"ok": True}


@app.get("/api/qr")
async def qr(request: Request, data: str, init: str = ""):
    validate_init_data(request.headers.get("X-Init-Data", "") or init)
    img = qrcode.make(data, error_correction=ERROR_CORRECT_M, box_size=8, border=2)
    buf = BytesIO()
    img.save(buf, format="PNG")
    return Response(content=buf.getvalue(), media_type="image/png")


app.mount("/", StaticFiles(directory="app/webapp/static", html=True), name="static")
