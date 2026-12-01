from aiogram import Router, F
from aiogram.filters import CommandStart, Command
from aiogram.types import (
    Message,
    CallbackQuery,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    WebAppInfo,
)

from app import db
from app.config import config
from app import vpn

router = Router()


def main_kb() -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text="🚀 Купить VPN", callback_data="menu:buy")],
    ]
    if config.webapp_url:
        rows.append(
            [
                InlineKeyboardButton(
                    text="📱 Мини-апп",
                    web_app=WebAppInfo(url=config.webapp_url),
                )
            ]
        )
    rows.append(
        [
            InlineKeyboardButton(text="📋 Мой конфиг", callback_data="menu:my"),
            InlineKeyboardButton(text="❓ Помощь", callback_data="menu:help"),
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def plans_kb() -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton(
                text=f"{plan['title']} — {plan['stars']} ⭐",
                callback_data=f"buy:{plan_id}",
            )
        ]
        for plan_id, plan in config.plans.items()
    ]
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="menu:main")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


@router.message(CommandStart())
async def cmd_start(message: Message) -> None:
    await db.upsert_user(message.from_user.id, message.from_user.username)
    await message.answer(
        "⚡ <b>Theta VPN</b>\n\n"
        "Быстрый и приватный VPN прямо в Telegram.\n"
        "Без логов, без слежки — оплати звёздами и пользуйся.\n\n"
        "Выбери действие:",
        reply_markup=main_kb(),
    )


@router.message(Command("mysub"))
async def cmd_mysub(message: Message) -> None:
    text = await subscription_text(message.from_user.id)
    await message.answer(text, reply_markup=main_kb(), disable_web_page_preview=True)


async def subscription_text(telegram_id: int) -> str:
    sub = await db.get_subscription(telegram_id)
    if not sub or sub["expired"]:
        return (
            "📭 У вас нет активной подписки.\n"
            "Нажмите «🚀 Купить VPN», чтобы подключиться."
        )
    return (
        "✅ <b>Подписка активна</b>\n\n"
        f"Тариф: <b>{sub['plan_id']}</b>\n"
        f"Действует до: <b>{sub['expires_at']} UTC</b>\n\n"
        "Подключение: открой мини-апп и нажми «Подключить в Happ» или «INCY» —\n"
        "клиент настроится автоматически.\n\n"
        f"🔗 Конфиг:\n<code>{sub['config']}</code>"
    )


@router.callback_query(F.data.startswith("menu:"))
async def on_menu(cb: CallbackQuery) -> None:
    action = cb.data.split(":", 1)[1]
    if action == "main":
        await cb.message.edit_text(
            "⚡ <b>Theta VPN</b>\n\nВыбери действие:", reply_markup=main_kb()
        )
    elif action == "buy":
        await cb.message.edit_text(
            "💳 <b>Выберите тариф</b>\n\nОплата — Telegram Stars ⭐:",
            reply_markup=plans_kb(),
        )
    elif action == "my":
        text = await subscription_text(cb.from_user.id)
        await cb.message.edit_text(text, reply_markup=main_kb(), disable_web_page_preview=True)
    elif action == "help":
        await cb.message.edit_text(
            "❓ <b>Помощь</b>\n\n"
            "1. Купите подписку.\n"
            "2. Откройте мини-апп — там конфиг и QR-код.\n"
            "3. Импортируйте конфиг в клиент (v2rayNG, Hiddify, Outline и т.п.).\n"
            "4. Подключайтесь.\n\n"
            "Проблемы? Напишите /support <вопрос>.",
            reply_markup=main_kb(),
        )
    await cb.answer()
