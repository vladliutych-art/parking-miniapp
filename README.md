# IT Parking

Сервис парковки в виде Telegram Mini App: схема мест, постановка и выезд машины,
история стоянок и управление местами для администратора.

Бот: [@it_parking_bot](https://t.me/it_parking_bot)

## Как устроено

```
parking/
├── app.py          приложение Flask, сессия базы на каждый запрос
├── pages.py        страница мини-аппа
├── templates/      HTML мини-аппа
├── static/         стили и JavaScript (Telegram WebApp API)
├── api.py          JSON API: Blueprint + MethodView
├── schemas.py      проверка запросов и ответы (pydantic)
├── telegram.py     проверка подписи данных Telegram (initData)
├── models.py       модели SQLAlchemy: Spot, Parking
├── repository.py   запросы к базе
└── service.py      правила парковки
migrations/         миграции Alembic
tests/              тесты pytest
```

- **Слои:** API принимает запрос и отдаёт ответ, сервис отвечает за правила,
  репозиторий — за работу с базой.
- **Авторизация:** каждый запрос несёт заголовок `Authorization: tma <initData>`.
  Сервер проверяет HMAC-подпись Telegram и срок её действия (24 часа).
- **Права:** забрать можно только свою машину; чужие номера на схеме видит только
  администратор; места добавляет и удаляет только администратор (`ADMIN_IDS` в `.env`).
- **Защита от двойной постановки** на уровне базы: частичные уникальные индексы
  «одна активная стоянка на место» и «одна активная стоянка на номер машины».
- Размеры мест: `compact`, `regular`, `large`.

## Установка

```powershell
py -3.14 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
copy .env.example .env   # и вписать BOT_TOKEN
python -m alembic upgrade head
```

## Мини-апп

- **Парковка:** сколько свободно мест каждого размера, схема (свободно / занято / моя машина),
  мои машины с временем стоянки, форма «Поставить машину».
- **История:** мои стоянки со временем; администратор может включить всю историю.
- **Места** (только администратор): добавить место; удалить свободное место — нажатием на схеме.
- Подстраивается под светлую и тёмную тему Telegram, использует виброотклик и окна Telegram.

## API

| Метод | Адрес | Что делает | Кто |
|---|---|---|---|
| GET | `/api/me` | кто я и админ ли | все |
| GET | `/api/garage` | схема мест и сколько свободно по размерам | все |
| POST | `/api/parkings` | поставить машину `{license_plate, vehicle_size}` | все |
| POST | `/api/parkings/leave` | забрать машину `{license_plate}` | владелец, админ |
| GET | `/api/parkings/history` | моя история; `?all=true` — вся | все / админ |
| POST | `/api/spots` | добавить место `{number, type}` | админ |
| DELETE | `/api/spots/<number>` | удалить свободное место | админ |

Ошибки приходят в JSON: `{"error": "..."}` с кодами 401, 403, 404, 409, 422.

## Тесты

```powershell
python -m pytest
python -m ruff check .
```
