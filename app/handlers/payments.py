from aiogram import Router, F, Bot
from aiogram.types import Message, CallbackQuery, PreCheckoutQuery, LabeledPrice

from app import db
from app.config import config
from app import vpn

router = Router()


def plan_by_id(plan_id: str) -> dict | None:
    return config.plans.get(plan_id)


@router.callback_query(F.data.startswith("buy:"))
async def on_buy(cb: CallbackQuery) -> None:
    plan_id = cb.data.split(":", 1)[1]
    plan = plan_by_id(plan_id)
    if not plan:
        await cb.answer("Тариф не найден", show_alert=True)
        return
    await cb.message.answer_invoice(
        title=f"Theta VPN — {plan['title']}",
        description="Доступ к VPN-серверам Theta VPN",
        payload=f"theta:{plan_id}",
        currency="XTR",
        prices=[LabeledPrice(label="Theta VPN", amount=plan["stars"])],
        provider_token="",
    )
    await cb.answer()


@router.pre_checkout_query()
async def on_pre_checkout(q: PreCheckoutQuery) -> None:
    await q.ok()


@router.message(F.successful_payment)
async def on_successful_payment(message: Message, bot: Bot) -> None:
    sp = message.successful_payment
    plan_id = sp.invoice_payload.split(":", 1)[1]
    plan = plan_by_id(plan_id)
    if not plan:
        await message.answer("Оплата получена, но тариф не найден. Напишите в поддержку.")
        return

    await db.upsert_user(message.from_user.id, message.from_user.username)
    await db.record_payment(message.from_user.id, plan_id, sp.total_amount, sp.telegram_payment_charge_id)

    sub = await db.get_subscription(message.from_user.id)
    config_value = sub.get("config") if sub else None
    if not config_value:
        try:
            config_value = await vpn.provider.create_user(
                message.from_user.id, message.from_user.username
            )
        except Exception as e:
            await message.answer(
                "Оплата прошла, но выдать конфиг не удалось — уже чиню. "
                "Напишите в поддержку, я разберусь вручную."
            )
            await message.bot.send_message(
                config.admin_ids[0],
                f"[Theta VPN] Ошибка выдачи конфига для {message.from_user.id}: {e!r}",
            )
            return

    expires_at = await db.activate_subscription(
        message.from_user.id, plan_id, plan["days"], config_value
    )

    await message.answer(
        "✅ Оплата прошла!\n\n"
        f"Тариф: <b>{plan['title']}</b>\n"
        f"Действует до: <b>{expires_at}</b>\n\n"
        "Открой мини-апп и нажми «⚡ Подключить в Happ» — клиент "
        "настроится сам (или «INCY», если пользуешься им)."
    )
    for admin_id in config.admin_ids:
        try:
            await bot.send_message(
                admin_id,
                f"💰 {message.from_user.username or message.from_user.id} купил {plan['title']} "
                f"за {sp.total_amount} ⭐",
            )
        except Exception:
            pass
