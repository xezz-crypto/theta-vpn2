from aiogram import Router, F, Bot
from aiogram.filters import CommandStart, Command, CommandObject
from aiogram.types import (
    Message,
    CallbackQuery,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    WebAppInfo,
)

from app import db, billing
from app.config import config
from app import vpn

router = Router()


def ref_link(bot_username: str, telegram_id: int) -> str:
    return f"https://t.me/{bot_username}?start=ref{telegram_id}"


async def main_kb(telegram_id: int | None = None) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text="\u2705 \u041f\u043e\u0434\u043a\u043b\u044e\u0447\u0438\u0442\u044c VPN", callback_data="menu:connect")],
        [
            InlineKeyboardButton(text="\U0001f680 \u041a\u0443\u043f\u0438\u0442\u044c VPN", callback_data="menu:buy"),
            InlineKeyboardButton(text="\U0001f91d \u041f\u0430\u0440\u0442\u043d\u0451\u0440\u043a\u0430", callback_data="menu:ref"),
        ],
    ]
    if config.trial_days > 0 and telegram_id and not await db.trial_used(telegram_id):
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"\U0001f381 \u041f\u0440\u043e\u0431\u043d\u044b\u0439 \u043f\u0435\u0440\u0438\u043e\u0434 \u2014 {config.trial_days} \u0434\u043d. \u0431\u0435\u0441\u043f\u043b\u0430\u0442\u043d\u043e",
                    callback_data="trial",
                )
            ]
        )
    rows.append(
        [
            InlineKeyboardButton(text="\U0001f4cb \u041c\u043e\u0439 \u043a\u043e\u043d\u0444\u0438\u0433", callback_data="menu:my"),
            InlineKeyboardButton(text="\u2753 \u041f\u043e\u043c\u043e\u0449\u044c", callback_data="menu:help"),
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def plans_kb() -> InlineKeyboardMarkup:
    rows = []
    for plan_id, plan in config.plans.items():
        rub = plan.get("price_rub")
        price = f"{plan['stars']} \u2b50 / {rub} \u20bd" if rub else f"{plan['stars']} \u2b50"
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"{plan['title']} \u2014 {price}",
                    callback_data=f"buy:{plan_id}",
                )
            ]
        )
    if config.stars_shop_url:
        rows.append(
            [InlineKeyboardButton(text="\u2b50 \u041d\u0435\u0442 \u0437\u0432\u0451\u0437\u0434? \u041a\u0443\u043f\u0438\u0442\u044c \u0437\u0434\u0435\u0441\u044c", url=config.stars_shop_url)]
        )
    rows.append([InlineKeyboardButton(text="\u2b05\ufe0f \u041d\u0430\u0437\u0430\u0434", callback_data="menu:main")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


@router.message(CommandStart())
async def cmd_start(message: Message, command: CommandObject | None = None) -> None:
    existing = await db.get_user(message.from_user.id)
    await db.upsert_user(message.from_user.id, message.from_user.username)

    payload = command.args if command else None
    if not existing and payload and payload.startswith("ref") and payload[3:].isdigit():
        referrer_id = int(payload[3:])
        if referrer_id != message.from_user.id and await db.get_user(referrer_id):
            if await db.set_referrer(message.from_user.id, referrer_id):
                expires_at = await billing.grant_referral_days(referrer_id)
                try:
                    if expires_at:
                        await message.bot.send_message(
                            referrer_id,
                            f"\U0001f91d \u041f\u043e \u0442\u0432\u043e\u0435\u0439 \u0441\u0441\u044b\u043b\u043a\u0435 \u043f\u0440\u0438\u0448\u0451\u043b "
                            f"{message.from_user.username or message.from_user.id}!\n"
                            f"+{config.ref_days} \u0434\u043d. \u043a \u043f\u043e\u0434\u043f\u0438\u0441\u043a\u0435 \n"
                            f"\u0414\u0435\u0439\u0441\u0442\u0432\u0443\u0435\u0442 \u0434\u043e: <b>{expires_at}</b>",
                        )
                except Exception:
                    pass
    await message.answer(
        "\u26a1 <b>Theta VPN</b>\n\n"
        "\u0411\u044b\u0441\u0442\u0440\u044b\u0439 \u0438 \u043f\u0440\u0438\u0432\u0430\u0442\u043d\u044b\u0439 VPN \u043f\u0440\u044f\u043c\u043e \u0432 Telegram.\n"
        "\u041e\u043f\u043b\u0430\u0442\u0430 \u0437\u0432\u0451\u0437\u0434\u0430\u043c\u0438 \u0438\u043b\u0438 \u043a\u0430\u0440\u0442\u043e\u0439 \u2014 \u0438 \u043f\u043e\u043b\u044c\u0437\u0443\u0439\u0441\u044f.\n\n"
        "\u0412\u044b\u0431\u0435\u0440\u0438 \u0434\u0435\u0439\u0441\u0442\u0432\u0438\u0435:",
        reply_markup=await main_kb(message.from_user.id),
    )


@router.message(Command("mysub"))
async def cmd_mysub(message: Message) -> None:
    text = await subscription_text(message.from_user.id)
    await message.answer(
        text, reply_markup=await main_kb(message.from_user.id), disable_web_page_preview=True
    )


@router.message(Command("connect"))
async def cmd_connect(message: Message) -> None:
    await send_connect(message, message.from_user.id)


async def connect_config(telegram_id: int) -> str | None:
    sub = await db.get_subscription(telegram_id)
    if not sub or sub["expired"]:
        return None
    user_row = await db.get_user(telegram_id)
    fresh = await billing.ensure_config(telegram_id, user_row.get("username") if user_row else None)
    return fresh or sub["config"]


async def send_connect(message: Message, telegram_id: int) -> None:
    cfg = await connect_config(telegram_id)
    if not cfg:
        await message.answer(
            "\U0001f4ed \u0423 \u0432\u0430\u0441 \u043d\u0435\u0442 \u0430\u043a\u0442\u0438\u0432\u043d\u043e\u0439 \u043f\u043e\u0434\u043f\u0438\u0441\u043a\u0438.\n"
            "\u0412\u043e\u0437\u044c\u043c\u0438 \u043f\u0440\u043e\u0431\u043d\u044b\u0439 \u043f\u0435\u0440\u0438\u043e\u0434 \u0438\u043b\u0438 \u043e\u0444\u043e\u0440\u043c\u0438 \u043f\u043e\u0434\u043f\u0438\u0441\u043a\u0443 \u2014 "
            "\u0438 \u043f\u043e\u044f\u0432\u0438\u0442\u0441\u044f \u043a\u043d\u043e\u043f\u043a\u0430 \u043f\u043e\u0434\u043a\u043b\u044e\u0447\u0435\u043d\u0438\u044f.",
            reply_markup=await main_kb(telegram_id),
        )
        return
    rows = []
    if config.webapp_url:
        rows.append(
            [
                InlineKeyboardButton(
                    text="\U0001f4f1 \u041f\u043e\u0434\u043a\u043b\u044e\u0447\u0438\u0442\u044c \u0432 \u043e\u0434\u0438\u043d \u0442\u0430\u043f",
                    web_app=WebAppInfo(url=config.webapp_url),
                )
            ]
        )
    rows.append([InlineKeyboardButton(text="\u2b05\ufe0f \u041d\u0430\u0437\u0430\u0434", callback_data="menu:main")])
    await message.answer(
        "\u26a1 <b>\u041f\u043e\u0434\u043a\u043b\u044e\u0447\u0435\u043d\u0438\u0435 VPN</b>\n\n"
        "1\ufe0f\u20e3 \u0423\u0441\u0442\u0430\u043d\u043e\u0432\u0438 <b>Happ</b> (Google Play / App Store) \u0438\u043b\u0438 <b>INCY</b>\n"
        "2\ufe0f\u20e3 \u0412 \u043f\u0440\u0438\u043b\u043e\u0436\u0435\u043d\u0438\u0438: \u00ab+\u00bb \u2192 \u00ab\u0414\u043e\u0431\u0430\u0432\u0438\u0442\u044c \u043f\u043e\u0434\u043f\u0438\u0441\u043a\u0443\u00bb (Import from URL)\n"
        "3\ufe0f\u20e3 \u0412\u0441\u0442\u0430\u0432\u044c \u0441\u0441\u044b\u043b\u043a\u0443 \u043d\u0438\u0436\u0435 \u2014 \u0441\u0435\u0440\u0432\u0435\u0440\u0430 \u0434\u043e\u0431\u0430\u0432\u044f\u0442\u0441\u044f \u0441\u0430\u043c\u0438 "
        "\u0438 \u0431\u0443\u0434\u0443\u0442 \u0430\u0432\u0442\u043e\u043c\u0430\u0442\u0438\u0447\u0435\u0441\u043a\u0438 \u043e\u0431\u043d\u043e\u0432\u043b\u044f\u0442\u044c\u0441\u044f\n\n"
        "\U0001f517 \u0422\u0432\u043e\u044f \u0441\u0441\u044b\u043b\u043a\u0430 \u2014 \u043d\u0430\u0436\u043c\u0438, \u0447\u0442\u043e\u0431\u044b \u0441\u043a\u043e\u043f\u0438\u0440\u043e\u0432\u0430\u0442\u044c:\n"
        f"<code>{cfg}</code>",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
        disable_web_page_preview=True,
    )


async def subscription_text(telegram_id: int) -> str:
    sub = await db.get_subscription(telegram_id)
    if not sub or sub["expired"]:
        return (
            "\U0001f4ed \u0423 \u0432\u0430\u0441 \u043d\u0435\u0442 \u0430\u043a\u0442\u0438\u0432\u043d\u043e\u0439 \u043f\u043e\u0434\u043f\u0438\u0441\u043a\u0438.\n"
            "\u041d\u0430\u0436\u043c\u0438\u0442\u0435 \u00ab\U0001f680 \u041a\u0443\u043f\u0438\u0442\u044c VPN\u00bb, \u0447\u0442\u043e\u0431\u044b \u043f\u043e\u0434\u043a\u043b\u044e\u0447\u0438\u0442\u044c\u0441\u044f."
        )
    return (
        "\u2705 <b>\u041f\u043e\u0434\u043f\u0438\u0441\u043a\u0430 \u0430\u043a\u0442\u0438\u0432\u043d\u0430</b>\n\n"
        f"\u0422\u0430\u0440\u0438\u0444: <b>{sub['plan_id']}</b>\n"
        f"\u0414\u0435\u0439\u0441\u0442\u0432\u0443\u0435\u0442 \u0434\u043e: <b>{sub['expires_at']} UTC</b>\n\n"
        "\u041f\u043e\u0434\u043a\u043b\u044e\u0447\u0435\u043d\u0438\u0435: \u043e\u0442\u043a\u0440\u043e\u0439 \u043c\u0438\u043d\u0438-\u0430\u043f\u043f \u0438 \u043d\u0430\u0436\u043c\u0438 \u00ab\u041f\u043e\u0434\u043a\u043b\u044e\u0447\u0438\u0442\u044c \u0432 Happ\u00bb \u0438\u043b\u0438 \u00abINCY\u00bb \u2014\n"
        "\u043a\u043b\u0438\u0435\u043d\u0442 \u043d\u0430\u0441\u0442\u0440\u043e\u0438\u0442\u0441\u044f \u0430\u0432\u0442\u043e\u043c\u0430\u0442\u0438\u0447\u0435\u0441\u043a\u0438.\n\n"
        f"\U0001f517 \u041a\u043e\u043d\u0444\u0438\u0433:\n<code>{sub['config']}</code>"
    )


@router.callback_query(F.data.startswith("menu:"))
async def on_menu(cb: CallbackQuery) -> None:
    action = cb.data.split(":", 1)[1]
    if action == "main":
        await cb.message.edit_text(
            "\u26a1 <b>Theta VPN</b>\n\n\u0412\u044b\u0431\u0435\u0440\u0438 \u0434\u0435\u0439\u0441\u0442\u0432\u0438\u0435:",
            reply_markup=await main_kb(cb.from_user.id),
        )
    elif action == "buy":
        text = (
            "\U0001f4b3 <b>\u0412\u044b\u0431\u0435\u0440\u0438\u0442\u0435 \u0442\u0430\u0440\u0438\u0444</b>\n\n"
            "\u041e\u043f\u043b\u0430\u0442\u0430 \u2014 Telegram Stars \u2b50 \u0438\u043b\u0438 \u043a\u0430\u0440\u0442\u043e\u0439 \u20bd:"
        )
        if config.stars_shop_url:
            text += (
                "\n\n\U0001f4ad \u041d\u0435\u0442 \u0437\u0432\u0451\u0437\u0434 \u043d\u0430 \u043e\u043f\u043b\u0430\u0442\u0443? \u041d\u0435 \u0431\u0435\u0434\u0430! "
                "\u0423 \u043d\u0430\u0441 \u0435\u0441\u0442\u044c \u0441\u0432\u043e\u0439 \u0431\u043e\u0442 \u0434\u043b\u044f \u043f\u0440\u043e\u0434\u0430\u0436\u0438 \u0437\u0432\u0451\u0437\u0434 \u2014 "
                f"\u0437\u0430\u0445\u043e\u0434\u0438 \u0441\u043a\u043e\u0440\u0435\u0435: @{config.stars_shop_url.split('/')[-1]}"
            )
        await cb.message.edit_text(text, reply_markup=plans_kb(), disable_web_page_preview=True)
    elif action == "my":
        text = await subscription_text(cb.from_user.id)
        await cb.message.edit_text(
            text, reply_markup=await main_kb(cb.from_user.id), disable_web_page_preview=True
        )
    elif action == "connect":
        await send_connect(cb.message, cb.from_user.id)
    elif action == "ref":
        me = await cb.bot.me()
        link = ref_link(me.username, cb.from_user.id)
        user = await db.get_user(cb.from_user.id)
        balance = float(user.get("bonus_balance") or 0) if user else 0.0
        refs = await db.list_referrals(cb.from_user.id)
        paid = sum(1 for r in refs if r["paid"])
        lines = [
            "\U0001f91d <b>\u041f\u0430\u0440\u0442\u043d\u0451\u0440\u0441\u043a\u0430\u044f \u043f\u0440\u043e\u0433\u0440\u0430\u043c\u043c\u0430</b>\n",
            "\u2014 \u0437\u0430 \u043a\u0430\u0436\u0434\u043e\u0433\u043e \u043f\u0440\u0438\u0433\u043b\u0430\u0448\u0451\u043d\u043d\u043e\u0433\u043e: "
            f"<b>+{config.ref_days} \u0434\u043d.</b> \u043a \u043f\u043e\u0434\u043f\u0438\u0441\u043a\u0435;",
            f"\u2014 \u0441 \u043a\u0430\u0436\u0434\u043e\u0439 \u0435\u0433\u043e \u043e\u043f\u043b\u0430\u0442\u044b: <b>{config.ref_bonus_percent}%</b> "
            "\u043d\u0430 \u0431\u043e\u043d\u0443\u0441\u043d\u044b\u0439 \u0441\u0447\u0451\u0442.\n",
            "\U0001f4b0 \u0411\u043e\u043d\u0443\u0441\u043d\u044b\u0439 \u0441\u0447\u0451\u0442: "
            f"<b>{balance:g} \u20bd</b>",
            "\U0001f465 \u041f\u0440\u0438\u0433\u043b\u0430\u0448\u0451\u043d\u043e: "
            f"<b>{len(refs)}</b> (\u043e\u043f\u043b\u0430\u0442\u0438\u043b\u0438: {paid})\n",
            "\U0001f517 \u0422\u0432\u043e\u044f \u0441\u0441\u044b\u043b\u043a\u0430:",
            f"<code>{link}</code>\n",
        ]
        if refs:
            lines.append("\U0001f4dc <b>\u0421\u043f\u0438\u0441\u043e\u043a \u043f\u0440\u0438\u0433\u043b\u0430\u0448\u0451\u043d\u043d\u044b\u0445:</b>")
            for r in refs[:15]:
                name = r["username"] or str(r["telegram_id"])
                mark = "\u2705" if r["paid"] else "\u23f3"
                lines.append(f"\u2014 {mark} {name}")
            if len(refs) > 15:
                lines.append(f"\u2026 \u0438 \u0435\u0449\u0451 {len(refs) - 15}")
        else:
            lines.append("\u041f\u043e\u043a\u0430 \u043d\u0438\u043a\u043e\u0433\u043e. \u041f\u043e\u0434\u0435\u043b\u0438\u0441\u044c \u0441\u0441\u044b\u043b\u043a\u043e\u0439!")
        await cb.message.edit_text("\n".join(lines), reply_markup=await main_kb(cb.from_user.id))
    elif action == "help":
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                *(
                    await main_kb(cb.from_user.id)
                ).inline_keyboard,
                [
                    InlineKeyboardButton(
                        text=f"\U0001f4ac \u041f\u043e\u0434\u0434\u0435\u0440\u0436\u043a\u0430 @{config.support_username}",
                        url=f"https://t.me/{config.support_username}",
                    )
                ],
            ]
        )
        await cb.message.edit_text(
            "\u2753 <b>\u041f\u043e\u043c\u043e\u0449\u044c</b>\n\n"
            "1. \u041a\u0443\u043f\u0438\u0442\u0435 \u043f\u043e\u0434\u043f\u0438\u0441\u043a\u0443 (Stars \u0438\u043b\u0438 \u043a\u0430\u0440\u0442\u043e\u0439).\n"
            "2. \u041e\u0442\u043a\u0440\u043e\u0439\u0442\u0435 \u043c\u0438\u043d\u0438-\u0430\u043f\u043f \u2014 \u0442\u0430\u043c \u043a\u043e\u043d\u0444\u0438\u0433 \u0438 QR-\u043a\u043e\u0434.\n"
            "3. \u041d\u0430\u0436\u043c\u0438\u0442\u0435 \u00ab\u041f\u043e\u0434\u043a\u043b\u044e\u0447\u0438\u0442\u044c \u0432 Happ\u00bb \u0438\u043b\u0438 \u00abINCY\u00bb \u2014 \u043a\u043b\u0438\u0435\u043d\u0442 \u043d\u0430\u0441\u0442\u0440\u043e\u0438\u0442\u0441\u044f \u0441\u0430\u043c.\n"
            "4. \u041f\u043e\u0434\u043a\u043b\u044e\u0447\u0430\u0439\u0442\u0435\u0441\u044c.\n\n"
            f"\u041f\u0440\u043e\u0431\u043b\u0435\u043c\u044b? \u041d\u0430\u043f\u0438\u0448\u0438\u0442\u0435 \u0432 \u043f\u043e\u0434\u0434\u0435\u0440\u0436\u043a\u0443: @{config.support_username}",
            reply_markup=kb,
        )
    await cb.answer()


@router.callback_query(F.data == "trial")
async def on_trial(cb: CallbackQuery) -> None:
    if config.trial_days <= 0:
        await cb.answer("\u041f\u0440\u043e\u0431\u043d\u044b\u0439 \u043f\u0435\u0440\u0438\u043e\u0434 \u043e\u0442\u043a\u043b\u044e\u0447\u0451\u043d", show_alert=True)
        return
    if await db.trial_used(cb.from_user.id):
        await cb.answer("\u041f\u0440\u043e\u0431\u043d\u044b\u0439 \u043f\u0435\u0440\u0438\u043e\u0434 \u0443\u0436\u0435 \u0438\u0441\u043f\u043e\u043b\u044c\u0437\u043e\u0432\u0430\u043d", show_alert=True)
        return
    sub = await db.get_subscription(cb.from_user.id)
    if sub and not sub["expired"]:
        await cb.answer("\u0423 \u0432\u0430\u0441 \u0443\u0436\u0435 \u0435\u0441\u0442\u044c \u0430\u043a\u0442\u0438\u0432\u043d\u0430\u044f \u043f\u043e\u0434\u043f\u0438\u0441\u043a\u0430", show_alert=True)
        return

    await db.upsert_user(cb.from_user.id, cb.from_user.username)
    await db.mark_trial_used(cb.from_user.id)
    try:
        config_value = await vpn.provider.create_user(cb.from_user.id, cb.from_user.username)
    except Exception as e:
        for admin_id in config.admin_ids:
            try:
                await cb.bot.send_message(
                    admin_id,
                    f"[Theta VPN] \u041e\u0448\u0438\u0431\u043a\u0430 \u0432\u044b\u0434\u0430\u0447\u0438 \u0442\u0440\u0438\u0430\u043b\u0430 \u0434\u043b\u044f {cb.from_user.id}: {e!r}",
                )
            except Exception:
                pass
        await cb.message.answer(
            "\u26a0\ufe0f \u041d\u0435 \u0443\u0434\u0430\u043b\u043e\u0441\u044c \u0432\u044b\u0434\u0430\u0442\u044c \u0434\u043e\u0441\u0442\u0443\u043f. \u041d\u0430\u043f\u0438\u0448\u0438 \u0432 \u043f\u043e\u0434\u0434\u0435\u0440\u0436\u043a\u0443 \u2014 \u0440\u0430\u0437\u0431\u0435\u0440\u0451\u043c\u0441\u044f \u0432\u0440\u0443\u0447\u043d\u0443\u044e."
        )
        await cb.answer()
        return

    expires_at = await db.activate_subscription(cb.from_user.id, "trial", config.trial_days, config_value)
    await cb.message.answer(
        "\U0001f381 <b>\u041f\u0440\u043e\u0431\u043d\u044b\u0439 \u043f\u0435\u0440\u0438\u043e\u0434 \u0430\u043a\u0442\u0438\u0432\u0438\u0440\u043e\u0432\u0430\u043d!</b>\n\n"
        f"\u0414\u0435\u0439\u0441\u0442\u0432\u0443\u0435\u0442 \u0434\u043e: <b>{expires_at}</b> ({config.trial_days} \u0434\u043d.)\n\n"
        "\u041e\u0442\u043a\u0440\u043e\u0439 \u043c\u0438\u043d\u0438-\u0430\u043f\u043f \u0438 \u043d\u0430\u0436\u043c\u0438 \u00ab\u26a1 \u041f\u043e\u0434\u043a\u043b\u044e\u0447\u0438\u0442\u044c \u0432 Happ\u00bb \u2014 "
        "\u043a\u043b\u0438\u0435\u043d\u0442 \u043d\u0430\u0441\u0442\u0440\u043e\u0438\u0442\u0441\u044f \u0441\u0430\u043c (\u0438\u043b\u0438 \u00abINCY\u00bb)."
    )
    for admin_id in config.admin_ids:
        try:
            await cb.bot.send_message(
                admin_id,
                f"\U0001f381 {cb.from_user.username or cb.from_user.id} \u0432\u0437\u044f\u043b \u0442\u0440\u0438\u0430\u043b ({config.trial_days} \u0434\u043d.)",
            )
        except Exception:
            pass
    await cb.answer()
