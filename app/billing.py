import logging

from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

from app import db, vpn
from app.config import config

logger = logging.getLogger("theta")


async def ensure_config(telegram_id: int, username: str | None) -> str | None:
    sub = await db.get_subscription(telegram_id)
    if sub and sub.get("config"):
        return sub["config"]
    try:
        return await vpn.provider.create_user(telegram_id, username)
    except Exception as e:
        logger.error("failed to issue config for %s: %r", telegram_id, e)
        return None


async def fulfill_payment(telegram_id: int, plan_id: str) -> str | None:
    plan = config.plans.get(plan_id)
    if not plan:
        return None
    user = await db.get_user(telegram_id)
    config_value = await ensure_config(telegram_id, user.get("username") if user else None)
    if not config_value:
        return None
    return await db.activate_subscription(telegram_id, plan_id, plan["days"], config_value)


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
