# ⚡ Theta VPN

Готовый каркас VPN-бота для Telegram: оплата Telegram Stars, мини-апп с QR-кодом и конфигом, подключение к Marzban / Outline / любому ручному конфигу, коннект в один тап через **Happ** и **INCY**.

## Структура

```
theta-vpn/
├── bot.py                 # точка входа бота (long polling)
├── render.yaml            # blueprint для деплоя на Render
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
│       ├── main.py        # /api/profile (валидация initData), /api/qr, /api/health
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

## Вариант А: деплой на Koyeb (без карты и своего сервера)

1. Запушь репозиторий на GitHub (уже сделано).
2. Зарегистрируйся на [koyeb.com](https://www.koyeb.com) через GitHub.
3. **Create App → GitHub** → выбери репозиторий `theta-vpn2` → builder определит Dockerfile сам.
4. В настройках сервиса:
   - **Exposed port**: `8080`, протокол HTTP;
   - **Health check**: путь `/api/health`;
   - **Environment variables**: `BOT_TOKEN`, `ADMIN_IDS`, `WEBAPP_SECRET` (= токен бота),
     `VPN_PROVIDER=manual`, `MANUAL_CONFIG_URL` (тестовый конфиг). `WEBAPP_URL` пока не ставь.
5. **Deploy** → получишь URL вида `https://theta-vpn2-xxxx.koyeb.app`.
6. Добавь env-переменную `WEBAPP_URL` = этот URL → сервис передеплоится.
7. В BotFather: `/setmenubutton` → URL = тот же `https://theta-vpn2-xxxx.koyeb.app`.

Нюансы бесплатного тарифа Koyeb: 512 MB RAM, инстанс один, при простое может засыпать,
диск эфемерный (база SQLite очищается при рестарте/деплое). Для боевого режима — Starter
на Koyeb, Render (Starter) или VPS.

## Вариант А-2: деплой на Render

1. Запушь репозиторий на GitHub.
2. На [render.com](https://dashboard.render.com) → **New → Blueprint** → выбери репозиторий.
   Render подхватит `render.yaml` и создаст один сервис, где работают сразу и бот, и мини-апп.
3. При создании заполни переменные: `BOT_TOKEN`, `ADMIN_IDS`, `VPN_PROVIDER` (+ параметры провайдера),
   `WEBAPP_SECRET` (= токен бота). `WEBAPP_URL` пока оставь пустым.
4. После первого деплоя скопируй URL сервиса вида `https://theta-vpn-xxxx.onrender.com`,
   вставь его в `WEBAPP_URL` (Environment) — сервис перезапустится сам.
5. В BotFather: `/setmenubutton` → URL = тот же `https://theta-vpn-xxxx.onrender.com`.

Нюансы:

- Диск и постоянное хранилище есть только на платном плане (Starter). На free-плане база SQLite
  будет очищаться при каждом деплое — для теста норм, для продакшена возьми Starter или VPS.
- Render засыпает бесплатный сервис при простое — бот перестаёт отвечать. Ещё аргумент за Starter.

### Вариант А-3: Railway (используется, карта не нужна)

1. На [railway.com](https://railway.com) → **New Project → Deploy from GitHub repo** → выбери репозиторий.
2. В **Variables** добавь: `BOT_TOKEN`, `ADMIN_IDS`, `VPN_PROVIDER=manual`, `MANUAL_CONFIG_URL`, `WEBAPP_SECRET` (= токен бота), `WEBAPP_URL` (пока пусто).
3. В **Settings → Networking → Generate Domain**, порт `8080`. Скопируй выданный URL в переменную `WEBAPP_URL` и нажми **Apply changes**.
4. В BotFather: `/setmenubutton` → URL = тот же Railway-домен.
5. Добавь **Volume**, примонтируй к `/app/data` и поставь `DB_PATH=/app/data/theta.db`, чтобы база переживала деплои.

Продакшен на своём VPS — `docker compose up -d --build` (две службы: `bot` и `webapp`).

## Подключение клиентов: Happ и INCY

В мини-аппе после оплаты появляются кнопки — клиент настраивается в одно нажатие:

- **Happ** → deep link `happ://add/<base64 конфига>`;
- **INCY** → deep link `incy://add/<конфиг>` (по [документации INCY](https://docs.incy.cc/deep-links/)
  принимает и ссылку подписки, и `vless://`-конфиг).

Это работает и с обычным `vless://`-конфигом, и с подпиской (subscription URL). С Marzban
лучше использовать именно подписку (`subscription_url`) — она сама обновляет серверы у клиента:
в `app/vpn/marzban.py` бот уже сохраняет её как конфиг, ничего дополнительно делать не нужно.

INCY также поддерживает обфусцированные ссылки `incy://crypt1/...` (чтобы URL подписки не
палялся в пересылках) — при желании генерируй их через npm-пакет `@incy/link-encoder` на бэкенде.

Добавить другой клиент (v2rayNG, Streisand, V2Box…) — одна строка в `connect()`
в `app/webapp/static/index.html`:

```js
// v2rayNG: 'v2rayng://install-sub?url=' + encodeURIComponent(c)
```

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
PLANS={"1m":{"title":"1 месяц","days":30,"stars":150,"price_rub":199},"3m":{"title":"3 месяца","days":90,"stars":350,"price_rub":449},"12m":{"title":"12 месяцев","days":365,"stars":990,"price_rub":1190}}
```

Продление: если подписка активна, новая оплата добавляет дни к текущей дате окончания. Все платежи логируются в таблицу `payments`, админам приходит уведомление.

### Оплата картой через Platega

1. Зарегистрируйся на [platega.io](https://platega.io), в личном кабинете возьми **Merchant ID** и **Secret Key**.
2. Добавь переменные в Railway:

```env
PLATEGA_MERCHANT_ID=твой-merchant-id
PLATEGA_SECRET=твой-secret-key
PLATEGA_BASE_URL=https://app.platega.io
PLATEGA_CARD_METHOD=10
```

   `PLATEGA_CARD_METHOD` — код платёжного метода: `10` — карты МИР/Visa/Mastercard (RUB), `2` — СБП по QR, `13` — крипта.
3. В личном кабинете Platega укажи webhook-URL:

```
https://<твой-домен-railway>/api/platega/webhook
```

   Platega шлёт туда `X-MerchantId` / `X-Secret` и статус `CONFIRMED` — бот сам активирует подписку и напишет пользователю. Есть и резервный путь: кнопка «🔄 Проверить оплату» опрашивает статус транзакции напрямую.
4. Цены в рублях задаются в `PLANS` полем `price_rub`.

### Пробный период

- `TRIAL_DAYS` (по умолчанию `7`) — сколько дней бесплатного доступа. `0` отключает триал.
- В меню появляется кнопка «🎁 Пробный период» — выдаёт конфиг и подписку на N дней, один раз на пользователя (колонка `trial_used` в таблице `users`).
- Если у пользователя уже есть активная подписка, триал недоступен.

### Бесплатные сервера

Кнопка «🆓 Бесплатные сервера» в меню показывает список конфигов, которые можно копировать в Happ/INCY без оплаты. Задаётся переменной `FREE_SERVERS` (env, JSON):

```env
FREE_SERVERS=[{"title":"Free Netherlands","config":"vless://..."},{"title":"Free Sub","config":"https://sub.example.com/s/xxx"}]
```

- Пустой список — кнопка скрыта.
- Можно давать и `vless://`-конфиги, и ссылки на подписки.

### Партнёрская программа

- `REF_DAYS` (по умолчанию `7`) — сколько дней добавляется пригласившему за каждого друга, который пришёл по его ссылке.
- `REF_BONUS_PERCENT` (по умолчанию `40`) — процент с каждой оплаты приглашённого, падает на бонусный счёт (в рублях, от `price_rub` тарифа).
- Кнопка «🤝 Партнёрка» показывает: персональную ссылку `https://t.me/<бот>?start=ref<id>`, бонусный баланс, количество приглашённых и список (с отметкой, кто оплатил).
- Приглашённый фиксируется только один раз (первый `/start` по ссылке); сам себя пригласить нельзя; повторная оплата одного друга снова даёт 40%.

## Мини-апп

- `/api/profile` — статус подписки и конфиг (валидация `initData` по HMAC, см. `app/webapp/main.py`).
- `/api/qr` — QR-код конфига для импорта в клиент одним сканированием.
- `/api/health` — health-check (используется Render).
- UI: `app/webapp/static/index.html` — тёмная тема, кнопки Happ/INCY, «Скопировать конфиг», haptic feedback.

## Что докрутить самому (подключишь по мере надобности)

- Ограничение трафика/скорости — на стороне панели (Marzban `data_limit`).
- Реферальная система — таблица `users` уже хранит всех, добавь колонку `referrer_id`.
- Автопроверку истёкших подписок и отзыв ключей — cron/скрипт с `db.get_subscription` + `vpn.provider.revoke_user`.
