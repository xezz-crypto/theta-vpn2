# ⚡ Theta VPN

Готовый каркас VPN-бота для Telegram: оплата Telegram Stars, мини-апп с QR-кодом и конфигом, подключение к Marzban / Outline / любому ручному конфигу.

## Структура

```
theta-vpn/
├── bot.py                 # точка входа бота (long polling)
├── app/
│   ├── config.py          # все настройки через переменные окружения
│   ├── db.py              # SQLite: пользователи, подписки, платежи
│   ├── handlers/
│   │   ├── user.py        # /start, меню, тарифы, /mysub
│   │   └── payments.py    # инвойсы Stars, pre_checkout, выдача конфига
│   ├── vpn/               # VPN-бэкенды (выбирается через VPN_PROVIDER)
│   │   ├── marzban.py     # Marzban panel API
│   │   ├── outline.py     # Outline server API
│   │   └── manual.py      # один общий конфиг (для теста)
│   └── webapp/            # мини-апп (FastAPI + Telegram WebApp)
│       ├── main.py        # /api/profile (валидация initData), /api/qr
│       └── static/index.html
├── requirements.txt
├── Dockerfile
└── docker-compose.yml
```

## Быстрый старт (тестовый режим)

1. Создай бота у [@BotFather](https://t.me/BotFather), включи Payments → Telegram Stars.
2. Скопируй `.env.example` в `.env` и заполни:

```env
BOT_TOKEN=токен_от_botfather
ADMIN_IDS=твой_telegram_id
WEBAPP_URL=https://твой-домен        # обязателен HTTPS
WEBAPP_SECRET=тот_же_токен_бота
VPN_PROVIDER=manual
MANUAL_CONFIG_URL=vless://тестовый-конфиг
```

3. Локально:

```bash
pip install -r requirements.txt
python bot.py                                    # бот
uvicorn app.webapp.main:app --port 8080          # мини-апп
```

4. HTTPS для мини-аппа (Telegram работает только по https):

```bash
cloudflared tunnel --url http://localhost:8080   # быстрый вариант для теста
```

или через Caddy/Nginx на VPS. Полученный URL вставь в `WEBAPP_URL`.

5. В BotFather: `/setmenubutton` → выбери бота → URL мини-аппа.

Продакшен — `docker compose up -d --build` (две службы: `bot` и `webapp`).

## Подключение реального VPN

### Marzban (рекомендуется)

```env
VPN_PROVIDER=marzban
MARZBAN_URL=https://panel.example.com
MARZBAN_USERNAME=admin
MARZBAN_PASSWORD=пароль
```

Каждому оплатившему бот создаёт юзера в панели и выдаёт `subscription_url`. Срок/лимит подписки контролируются на стороне Marzban; чтобы бот продлевал `expire` в панели — добавь вызов `PATCH /api/user/{username}` в `db.activate_subscription`/`payments.py`.

### Outline

```env
VPN_PROVIDER=outline
OUTLINE_API_URL=https://.../access-keys/<secret>
```

### Свой протокол

Наследуй `app/vpn/base.py::VpnProvider` (методы `create_user`, `revoke_user`) и добавь ветку в `app/vpn/__init__.py::get_provider`.

## Оплата

Работает из коробки через Telegram Stars (валюта `XTR`, провайдер-токен не нужен). Тарифы задаются в `PLANS` (env, JSON):

```env
PLANS={"1m":{"title":"1 месяц","days":30,"stars":150},"3m":{"title":"3 месяца","days":90,"stars":350}}
```

Продление: если подписка активна, новая оплата добавляет дни к текущей дате окончания. Всё платежи логируются в таблицу `payments`, админам приходит уведомление.

Хочешь принимать карты/крипту — добавь YooKassa или CryptoBot по аналогии с `handlers/payments.py` (тот же флоу: инвойс → подтверждение → `activate_subscription`).

## Мини-апп

- `/api/profile` — статус подписки и конфиг (валидация `initData` по HMAC, см. `app/webapp/main.py`).
- `/api/qr` — QR-код конфига для импорта в клиент одним сканированием.
- UI: `app/webapp/static/index.html` — тёмная тема, кнопка «Скопировать конфиг», haptic feedback.

## Что докрутить самому (подключишь по мере надобности)

- Ограничение трафика/скорости — на стороне панели (Marzban `data_limit`).
- Реферальная система — таблица `users` уже хранит всех, добавь колонку `referrer_id`.
- Автопроверку истёкших подписок и отзыв ключей — cron/скрипт с `db.get_subscription` + `vpn.provider.revoke_user`.
