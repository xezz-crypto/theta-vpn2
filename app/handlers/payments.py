from aiogram import Router, F, Bot
from aiogram.types import (
    Message,
    CallbackQuery,
    PreCheckoutQuery,
    LabeledPrice,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
)

from app import db, platega, billing
from app.config import config

router = Router()


def plan_by_id(plan_id: str) -> dict | None:
    return config.plans.get(plan_id)


def method_kb(plan_id: str) -> InlineKeyboardMarkup:
    plan = plan_by_id(plan_id)
    rub = plan.get("price_rub") if plan else None
    rows = [[InlineKeyboardButton(text=f"\u2b50 Telegram Stars \u2014 {plan['stars']} \u2b50", callback_data=f"pay:stars:{plan_id}")]]
    if rub:
        rows.append([InlineKeyboardButton(text=f"\U0001f4b3 \u041a\u0430\u0440\u0442\u0430 \u2014 {rub} \u20bd", callback_data=f"pay:card:{plan_id}")])
    if config.stars_shop_url:
        rows.append([InlineKeyboardButton(text="\u2b50 \u041d\u0435\u0442 \u0437\u0432\u0451\u0437\u0434? \u041a\u0443\u043f\u0438\u0442\u044c \u0437\u0434\u0435\u0441\u044c", url=config.stars_shop_url)])
    rows.append([InlineKeyboardButton(text="\u2b05\ufe0f \u041d\u0430\u0437\u0430\u0434", callback_data="menu:buy")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def send_invoice(target, plan_id: str) -> None:
    plan = plan_by_id(plan_id)
    await target.answer_invoice(
        title=f"Theta VPN \u2014 {plan['title']}",
        description="\u0414\u043e\u0441\u0442\u0443\u043f \u043a VPN-\u0441\u0435\u0440\u0432\u0435\u0440\u0430\u043c Theta VPN",
        payload=f"theta:{plan_id}",
        currency="XTR",
        prices=[LabeledPrice(label="Theta VPN", amount=plan["stars"])],
        provider_token="",
    )


@router.callback_query(F.data.startswith("buy:"))
async def on_buy(cb: CallbackQuery) -> None:
    plan_id = cb.data.split(":", 1)[1]
    plan = plan_by_id(plan_id)
    if not plan:
        await cb.answer("\u0422\u0430\u0440\u0438\u0444 \u043d\u0435 \u043d\u0430\u0439\u0434\u0435\u043d", show_alert=True)
        return
    if config.platega_enabled:
        text = (
            f"\U0001f4b3 <b>{plan['title']}</b>\n\n\u0412\u044b\u0431\u0435\u0440\u0438 \u0441\u043f\u043e\u0441\u043e\u0431 \u043e\u043f\u043b\u0430\u0442\u044b:"
        )
        if config.stars_shop_url:
            text += (
                "\n\n\U0001f4ad \u041d\u0435\u0442 \u0437\u0432\u0451\u0437\u0434 \u043d\u0430 \u043e\u043f\u043b\u0430\u0442\u0443? \u041d\u0435 \u0431\u0435\u0434\u0430! "
                "\u0423 \u043d\u0430\u0441 \u0435\u0441\u0442\u044c \u0441\u0432\u043e\u0439 \u0431\u043e\u0442 \u0434\u043b\u044f \u043f\u0440\u043e\u0434\u0430\u0436\u0438 \u0437\u0432\u0451\u0437\u0434 \u2014 "
                f"\u0437\u0430\u0445\u043e\u0434\u0438 \u0441\u043a\u043e\u0440\u0435\u0435: @{config.stars_shop_url.split('/')[-1]}"
            )
        await cb.message.edit_text(text, reply_markup=method_kb(plan_id))
    else:
        await send_invoice(cb.message, plan_id)
    await cb.answer()


@router.callback_query(F.data.startswith("pay:stars:"))
async def on_pay_stars(cb: CallbackQuery) -> None:
    plan_id = cb.data.split(":", 2)[2]
    if not plan_by_id(plan_id):
        await cb.answer("\u0422\u0430\u0440\u0438\u0444 \u043d\u0435 \u043d\u0430\u0439\u0434\u0435\u043d", show_alert=True)
        return
    await cb.answer()
    await send_invoice(cb.message, plan_id)


@router.callback_query(F.data.startswith("pay:card:"))
async def on_pay_card(cb: CallbackQuery) -> None:
    plan_id = cb.data.split(":", 2)[2]
    plan = plan_by_id(plan_id)
    if not plan:
        await cb.answer("\u0422\u0430\u0440\u0438\u0444 \u043d\u0435 \u043d\u0430\u0439\u0434\u0435\u043d", show_alert=True)
        return
    if not config.platega_enabled:
        await cb.answer("\u041e\u043f\u043b\u0430\u0442\u0430 \u043a\u0430\u0440\u0442\u043e\u0439 \u043d\u0435 \u043d\u0430\u0441\u0442\u0440\u043e\u0435\u043d\u0430", show_alert=True)
        return
    await cb.answer()
    try:
        data = await platega.create_transaction(
            amount=float(plan["price_rub"]),
            description=f"Theta VPN \u2014 {plan['title']}",
            return_url=config.webapp_url or "https://t.me",
            failed_url=config.webapp_url or "https://t.me",
            payload=plan_id,
        )
    except Exception as e:
        await cb.message.answer(
            "\u26a0\ufe0f \u041d\u0435 \u0443\u0434\u0430\u043b\u043e\u0441\u044c \u0441\u043e\u0437\u0434\u0430\u0442\u044c \u043f\u043b\u0430\u0442\u0451\u0436. \u041f\u043e\u043f\u0440\u043e\u0431\u0443\u0439 \u0435\u0449\u0451 \u0440\u0430\u0437 \u0438\u043b\u0438 \u043e\u043f\u043b\u0430\u0442\u0438 Stars."
        )
        for admin_id in config.admin_ids:
            try:
                await cb.bot.send_message(admin_id, f"[Theta VPN] \u041e\u0448\u0438\u0431\u043a\u0430 Platega: {e!r}")
            except Exception:
                pass
        return

    transaction_id = data.get("transactionId")
    redirect = data.get("redirect")
    if not transaction_id or not redirect:
        await cb.message.answer("\u26a0\ufe0f \u041f\u043b\u0430\u0442\u0451\u0436\u043d\u0430\u044f \u0441\u0438\u0441\u0442\u0435\u043c\u0430 \u0432\u0435\u0440\u043d\u0443\u043b\u0430 \u043e\u0448\u0438\u0431\u043a\u0443. \u041f\u043e\u043f\u0440\u043e\u0431\u0443\u0439 \u043f\u043e\u0437\u0436\u0435.")
        return

    await db.create_pending_payment(
        transaction_id, cb.from_user.id, plan_id, float(plan["price_rub"])
    )
    await cb.message.answer(
        f"\U0001f4b3 <b>{plan['title']}</b> \u2014 {plan['price_rub']} \u20bd\n\n"
        "\u041d\u0430\u0436\u043c\u0438 \u00ab\u041f\u0435\u0440\u0435\u0439\u0442\u0438 \u043a \u043e\u043f\u043b\u0430\u0442\u0435\u00bb \u0438 \u043e\u043f\u043b\u0430\u0442\u0438 \u043a\u0430\u0440\u0442\u043e\u0439.\n"
        "\u041f\u043e\u0441\u043b\u0435 \u043e\u043f\u043b\u0430\u0442\u044b \u043d\u0430\u0436\u043c\u0438 \u00ab\U0001f504 \u041f\u0440\u043e\u0432\u0435\u0440\u0438\u0442\u044c \u043e\u043f\u043b\u0430\u0442\u0443\u00bb \u2014 "
        "\u043f\u043e\u0434\u043f\u0438\u0441\u043a\u0430 \u0430\u043a\u0442\u0438\u0432\u0438\u0440\u0443\u0435\u0442\u0441\u044f \u0430\u0432\u0442\u043e\u043c\u0430\u0442\u0438\u0447\u0435\u0441\u043a\u0438.",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="\u25b6\ufe0f \u041f\u0435\u0440\u0435\u0439\u0442\u0438 \u043a \u043e\u043f\u043b\u0430\u0442\u0435", url=redirect)],
                [InlineKeyboardButton(text="\U0001f504 \u041f\u0440\u043e\u0432\u0435\u0440\u0438\u0442\u044c \u043e\u043f\u043b\u0430\u0442\u0443", callback_data=f"checkpay:{transaction_id}")],
            ]
        ),
        disable_web_page_preview=True,
    )


@router.callback_query(F.data.startswith("checkpay:"))
async def on_checkpay(cb: CallbackQuery) -> None:
    transaction_id = cb.data.split(":", 1)[1]
    pending = await db.get_pending_payment(transaction_id)
    if not pending or pending["telegram_id"] != cb.from_user.id:
        await cb.answer("\u041f\u043b\u0430\u0442\u0451\u0436 \u043d\u0435 \u043d\u0430\u0439\u0434\u0435\u043d", show_alert=True)
        return
    await cb.answer()
    if pending["status"] == platega.STATUS_CONFIRMED:
        await cb.message.answer("\u2705 \u042d\u0442\u043e\u0442 \u043f\u043b\u0430\u0442\u0451\u0436 \u0443\u0436\u0435 \u0437\u0430\u0447\u0438\u0442\u0435\u043d.")
        return
    try:
        data = await platega.get_transaction(transaction_id)
    except Exception:
        await cb.message.answer("\u26a0\ufe0f \u041d\u0435 \u0443\u0434\u0430\u043b\u043e\u0441\u044c \u043f\u0440\u043e\u0432\u0435\u0440\u0438\u0442\u044c \u0441\u0442\u0430\u0442\u0443\u0441. \u041f\u043e\u043f\u0440\u043e\u0431\u0443\u0439 \u0435\u0449\u0451 \u0440\u0430\u0437.")
        return
    status = data.get("status")
    if status == platega.STATUS_CONFIRMED:
        await fulfill_pending(cb.bot, transaction_id, pending)
    elif status in platega.FINAL_BAD_STATUSES:
        await cb.message.answer(f"\u274c \u041f\u043b\u0430\u0442\u0451\u0436 \u043d\u0435 \u043f\u0440\u043e\u0448\u0451\u043b ({status}). \u041e\u0431\u0440\u0430\u0442\u0438\u0441\u044c \u0432 \u043f\u043e\u0434\u0434\u0435\u0440\u0436\u043a\u0443.")
    else:
        await cb.message.answer("\u23f3 \u041f\u043b\u0430\u0442\u0451\u0436 \u0435\u0449\u0451 \u043d\u0435 \u043f\u043e\u0441\u0442\u0443\u043f\u0438\u043b. \u041f\u043e\u0434\u043e\u0436\u0434\u0438 \u043f\u0430\u0440\u0443 \u043c\u0438\u043d\u0443\u0442 \u0438 \u043d\u0430\u0436\u043c\u0438 \u00ab\U0001f504 \u041f\u0440\u043e\u0432\u0435\u0440\u0438\u0442\u044c \u043e\u043f\u043b\u0430\u0442\u0443\u00bb \u0441\u043d\u043e\u0432\u0430.")


async def fulfill_pending(bot: Bot, transaction_id: str, pending: dict) -> None:
    updated = await db.set_pending_status(transaction_id, platega.STATUS_CONFIRMED)
    if not updated:
        return
    plan_id = pending["plan_id"]
    expires_at = await billing.fulfill_payment(pending["telegram_id"], plan_id)
    if expires_at:
        await billing.notify_payment_success(pending["telegram_id"], plan_id, expires_at)
    else:
        try:
            await bot.send_message(
                pending["telegram_id"],
                "\u26a0\ufe0f \u041e\u043f\u043b\u0430\u0442\u0430 \u043f\u0440\u043e\u0448\u043b\u0430, \u043d\u043e \u0432\u044b\u0434\u0430\u0442\u044c \u043a\u043e\u043d\u0444\u0438\u0433 \u043d\u0435 \u0443\u0434\u0430\u043b\u043e\u0441\u044c. "
                "\u041d\u0430\u043f\u0438\u0448\u0438 \u0432 \u043f\u043e\u0434\u0434\u0435\u0440\u0436\u043a\u0443 \u2014 \u0440\u0430\u0437\u0431\u0435\u0440\u0451\u043c\u0441\u044f \u0432\u0440\u0443\u0447\u043d\u0443\u044e.",
            )
        except Exception:
            pass


@router.pre_checkout_query()
async def on_pre_checkout(q: PreCheckoutQuery) -> None:
    await q.ok()


@router.message(F.successful_payment)
async def on_successful_payment(message: Message, bot: Bot) -> None:
    sp = message.successful_payment
    plan_id = sp.invoice_payload.split(":", 1)[1]
    plan = plan_by_id(plan_id)
    if not plan:
        await message.answer("\u041e\u043f\u043b\u0430\u0442\u0430 \u043f\u043e\u043b\u0443\u0447\u0435\u043d\u0430, \u043d\u043e \u0442\u0430\u0440\u0438\u0444 \u043d\u0435 \u043d\u0430\u0439\u0434\u0435\u043d. \u041d\u0430\u043f\u0438\u0448\u0438\u0442\u0435 \u0432 \u043f\u043e\u0434\u0434\u0435\u0440\u0436\u043a\u0443.")
        return

    await db.upsert_user(message.from_user.id, message.from_user.username)
    await db.record_payment(message.from_user.id, plan_id, sp.total_amount, sp.telegram_payment_charge_id)

    expires_at = await billing.fulfill_payment(message.from_user.id, plan_id)
    if not expires_at:
        await message.answer(
            "\u041e\u043f\u043b\u0430\u0442\u0430 \u043f\u0440\u043e\u0448\u043b\u0430, \u043d\u043e \u0432\u044b\u0434\u0430\u0442\u044c \u043a\u043e\u043d\u0444\u0438\u0433 \u043d\u0435 \u0443\u0434\u0430\u043b\u043e\u0441\u044c \u2014 \u0443\u0436\u0435 \u0447\u0438\u043d\u044e. "
            "\u041d\u0430\u043f\u0438\u0448\u0438\u0442\u0435 \u0432 \u043f\u043e\u0434\u0434\u0435\u0440\u0436\u043a\u0443, \u044f \u0440\u0430\u0437\u0431\u0435\u0440\u0443\u0441\u044c \u0432\u0440\u0443\u0447\u043d\u0443\u044e."
        )
        await message.bot.send_message(
            config.admin_ids[0],
            f"[Theta VPN] \u041e\u0448\u0438\u0431\u043a\u0430 \u0432\u044b\u0434\u0430\u0447\u0438 \u043a\u043e\u043d\u0444\u0438\u0433\u0430 \u0434\u043b\u044f {message.from_user.id}",
        )
        return

    await billing.notify_payment_success(message.from_user.id, plan_id, expires_at)
    for admin_id in config.admin_ids:
        try:
            await bot.send_message(
                admin_id,
                f"\U0001f4b0 {message.from_user.username or message.from_user.id} \u043a\u0443\u043f\u0438\u043b {plan['title']} "
                f"\u0437\u0430 {sp.total_amount} \u2b50",
            )
        except Exception:
            pass
