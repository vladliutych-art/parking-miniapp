# IT Parking

> **English.** IT Parking is a Telegram Mini App for a small office car park. Drivers see a live map
> of free and taken spots, park and pick up their car in two taps and keep a history of their stays;
> the admin manages the spots. Backend: Flask + SQLAlchemy 2 + Alembic, Telegram `initData`
> signature check, bot via webhook. Frontend: plain JavaScript with the Telegram WebApp API.

Сервис парковки в виде Telegram Mini App: схема мест, постановка и выезд машины, история
стоянок и управление местами для администратора. Сделан для небольшой офисной парковки,
где водители — сотрудники с Telegram.

<p align="center">
  <img src="docs/screenshot.png" alt="Главный экран: моя машина и схема парковки" width="320">
</p>

Бот: [@it_parking_bot](https://t.me/it_parking_bot). Мини-апп запускается с компьютера разработчика
через туннель, постоянного хостинга пока нет, поэтому бот отвечает не всегда.

## Возможности

- **Парковка:** сколько свободно мест каждого размера, схема (свободно / занято / моя машина),
  мои машины со временем стоянки, постановка машины по номеру.
- **Номера машин** в белорусском формате `1234 AB-7`: маска ввода, кириллица переводится в латиницу.
- **История:** мои стоянки со временем; администратор видит историю всех.
- **Места** (только администратор): стандартная парковка на 12 мест одной кнопкой, добавление
  места, удаление свободного места нажатием на схеме.
- Светлая и тёмная тема Telegram, виброотклик, нативные окна Telegram.

## Стек

- Python 3.13+, Flask 3, SQLAlchemy 2 (dataclass-модели), Alembic, pydantic 2
- SQLite (частичные уникальные индексы)
- Telegram Bot API (webhook), Telegram WebApp API
- Фронтенд без сборки: HTML, CSS, JavaScript
- pytest, ruff

## Как устроено

- **Слои:** API принимает запрос и отдаёт ответ, сервис отвечает за правила парковки,
  репозиторий — за работу с базой.
- **Авторизация:** каждый запрос несёт заголовок `Authorization: tma <initData>`.
  Сервер проверяет HMAC-подпись Telegram и срок её действия (24 часа).
- **Права:** забрать можно только свою машину; чужие номера на схеме видит только
  администратор; места добавляет и удаляет только администратор (`ADMIN_IDS`).
- **Защита от двойной постановки** на уровне базы: частичные уникальные индексы
  «одна активная стоянка на место» и «одна активная стоянка на номер машины».
- **Время** хранится в UTC, API отдаёт его с часовым поясом, браузер показывает местное.
- **Бот** работает через webhook: Telegram присылает сообщение POST-запросом на
  `/telegram/webhook`, сервер сразу в ответе возвращает, что написать пользователю.
  Отдельный процесс для бота не нужен. Запросы без секретного заголовка
  `X-Telegram-Bot-Api-Secret-Token` отклоняются.

## Запуск локально

Нужны Python 3.13+ и бот от [@BotFather](https://t.me/BotFather).

```powershell
py -3.14 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
copy .env.example .env      # вписать BOT_TOKEN и ADMIN_IDS
python -m alembic upgrade head
```

Telegram открывает мини-апп только по `https://`, поэтому с компьютера приложение запускается
вместе с туннелем [cloudflared](https://github.com/cloudflare/cloudflared):

```powershell
python -m parking.run
```

Команда поднимает сервер, туннель `https://….trycloudflare.com` и на время запуска направляет
бота на него. Откройте бота в Telegram и нажмите кнопку «Парковка».

### На хостинге

Задайте `PUBLIC_URL` и `WEBHOOK_SECRET` и один раз выполните:

```powershell
python -m flask --app parking.app setup-bot
```

Команда направляет сообщения бота на сайт и ставит кнопку меню «Парковка».

### Переменные окружения

Полный список — в [`.env.example`](.env.example).

| Переменная | Зачем |
|---|---|
| `BOT_TOKEN` | токен бота от @BotFather, обязательно |
| `ADMIN_IDS` | Telegram ID администраторов через запятую |
| `PUBLIC_URL` | постоянный https-адрес сайта, нужен для `setup-bot` |
| `WEBHOOK_SECRET` | случайная строка для проверки запросов от Telegram |
| `CLOUDFLARED_PATH` | путь к cloudflared, если его нет в PATH |
| `DATABASE_URL` | необязательно, по умолчанию `parking.db` в корне проекта |
| `PORT` | необязательно, порт для `parking.run`, по умолчанию 5000 |

## API

| Метод | Адрес | Что делает | Кто |
|---|---|---|---|
| GET | `/api/me` | кто я и админ ли | все |
| GET | `/api/garage` | схема мест и сколько свободно по размерам | все |
| POST | `/api/parkings` | поставить машину `{license_plate, vehicle_size}` | все |
| POST | `/api/parkings/leave` | забрать машину `{license_plate}` | владелец, админ |
| GET | `/api/parkings/history` | моя история; `?all=true` — вся | все / админ |
| POST | `/api/spots` | добавить место `{number, type}` | админ |
| POST | `/api/spots/default` | создать стандартную парковку на 12 мест | админ |
| DELETE | `/api/spots/<number>` | удалить свободное место | админ |

Размеры мест и машин: `compact`, `regular`, `large`. Ошибки приходят в JSON:
`{"error": "..."}` с кодами 401, 403, 404, 409, 422.

## Структура проекта

```
parking/
├── app.py           приложение Flask, сессия базы на каждый запрос, команда setup-bot
├── api.py           JSON API: Blueprint + MethodView
├── schemas.py       проверка запросов и ответы (pydantic)
├── service.py       правила парковки
├── repository.py    запросы к базе
├── models.py        модели SQLAlchemy: Spot, Parking
├── telegram.py      проверка подписи данных Telegram (initData)
├── bot.py           ответы бота: /start и кнопка мини-аппа
├── webhook.py       приём сообщений бота от Telegram
├── telegram_api.py  вызовы Bot API: setWebhook, кнопка меню
├── run.py           локальный запуск: сервер + туннель
├── pages.py         страница мини-аппа
├── templates/       HTML мини-аппа
└── static/          стили и JavaScript (Telegram WebApp API)
migrations/          миграции Alembic
tests/               тесты pytest
docs/                скриншот для README
```

## Тесты

```powershell
python -m pytest
python -m ruff check .
python -m ruff format --check .
```

Планы на развитие — в [BACKLOG.md](BACKLOG.md).
