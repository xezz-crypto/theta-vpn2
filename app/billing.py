import logging

from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

from app import db, vpn
from app.config import config
from app.vpn.manual import ManualProvider

logger = logging.getLogger("theta")


async def ensure_config(telegram_id: int, username: str | None) -> str | None:
    sub = await db.get_subscription(telegram_id)
    current = sub.get("config") if sub else None
    migrate = (
        isinstance(vpn.provider, ManualProvider)
        and bool(config.webapp_url and config.webapp_secret)
    )
    if current and not migrate:
        return current
    if current and current.startswith(f"{config.webapp_url.rstrip('/')}/api/sub/"):
        return current
    try:
        fresh = await vpn.provider.create_user(telegram_id, username)
    except Exception as e:
        logger.error("failed to issue config for %s: %r", telegram_id, e)
        return current
    if current and fresh != current:
        await db.update_subscription_config(telegram_id, fresh)
    return fresh


async def fulfill_payment(telegram_id: int, plan_id: str) -> str | None:
    plan = config.plans.get(plan_id)
    if not plan:
        return None
    user = await db.get_user(telegram_id)
    config_value = await ensure_config(telegram_id, user.get("username") if user else None)
    if not config_value:
        return None
    expires_at = await db.activate_subscription(telegram_id, plan_id, plan["days"], config_value)
    await credit_referral_bonus(telegram_id, plan_id)
    return expires_at


async def grant_referral_days(inviter_id: int) -> str | None:
    if config.ref_days <= 0:
        return None
    user = await db.get_user(inviter_id)
    config_value = await ensure_config(inviter_id, user.get("username") if user else None)
    if not config_value:
        return None
    return await db.activate_subscription(inviter_id, "referral", config.ref_days, config_value)


async def credit_referral_bonus(payer_id: int, plan_id: str) -> None:
    plan = config.plans.get(plan_id, {})
    price_rub = plan.get("price_rub")
    if not price_rub:
        return
    payer = await db.get_user(payer_id)
    if not payer or not payer.get("referrer_id"):
        return
    referrer_id = payer["referrer_id"]
    bonus = round(float(price_rub) * config.ref_bonus_percent / 100, 2)
    total = await db.add_bonus(referrer_id, bonus)
    bot = Bot(token=config.bot_token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    try:
        await bot.send_message(
            referrer_id,
            f"\U0001f4b0 \u0422\u0432\u043e\u0439 \u043f\u0440\u0438\u0433\u043b\u0430\u0448\u0451\u043d\u043d\u044b\u0439 \u043e\u043f\u043b\u0430\u0442\u0438\u043b \u043f\u043e\u0434\u043f\u0438\u0441\u043a\u0443!\n"
            f"+{bonus} \u20bd ({config.ref_bonus_percent}%) \u043d\u0430 \u0431\u043e\u043d\u0443\u0441\u043d\u044b\u0439 \u0441\u0447\u0451\u0442.\n"
            f"\u0411\u0430\u043b\u0430\u043d\u0441: <b>{total} \u20bd</b>",
        )
    except Exception as e:
        logger.error("failed to notify referrer %s: %r", referrer_id, e)
    finally:
        await bot.session.close()


async def notify_payment_success(telegram_id: int, plan_id: str, expires_at: str) -> None:
    plan = config.plans.get(plan_id, {})
    title = plan.get("title", plan_id)
    user = await db.get_user(telegram_id)
    who = (user.get("username") if user else None) or str(telegram_id)
    bot = Bot(token=config.bot_token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    try:
        await bot.send_message(
            telegram_id,
            "\u2705 \u041e\u043f\u043b\u0430\u0442\u0430 \u043f\u0440\u043e\u0448\u043b\u0430!\n\n"
            f"\u0422\u0430\u0440\u0438\u0444: <b>{title}</b>\n"
            f"\u0414\u0435\u0439\u0441\u0442\u0432\u0443\u0435\u0442 \u0434\u043e: <b>{expires_at}</b>\n\n"
            "\u041e\u0442\u043a\u0440\u043e\u0439 \u043c\u0438\u043d\u0438-\u0430\u043f\u043f \u0438 \u043d\u0430\u0436\u043c\u0438 "
            "\u00ab\u26a1 \u041f\u043e\u0434\u043a\u043b\u044e\u0447\u0438\u0442\u044c \u0432 Happ\u00bb \u2014 \u043a\u043b\u0438\u0435\u043d\u0442 "
            "\u043d\u0430\u0441\u0442\u0440\u043e\u0438\u0442\u0441\u044f \u0441\u0430\u043c (\u0438\u043b\u0438 \u00abINCY\u00bb, \u0435\u0441\u043b\u0438 \u043f\u043e\u043b\u044c\u0437\u0443\u0435\u0448\u044c\u0441\u044f \u0438\u043c).",
        )
        for admin_id in config.admin_ids:
            try:
                await bot.send_message(
                    admin_id,
                    f"\U0001f4b3 {who} \u043e\u043f\u043b\u0430\u0442\u0438\u043b \u043a\u0430\u0440\u0442\u043e\u0439: {title} ({plan_id})",
                )
            except Exception:
                pass
    except Exception as e:
        logger.error("failed to notify %s: %r", telegram_id, e)
    finally:
        await bot.session.close()
