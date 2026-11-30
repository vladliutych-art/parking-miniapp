# IT Parking

Сервис парковки в виде Telegram Mini App: схема мест, постановка и выезд машины,
история стоянок и управление местами для администратора.

Бот: [@it_parking_bot](https://t.me/it_parking_bot)

## Как устроено

```
parking/
├── models.py       модели SQLAlchemy: Spot, Parking
├── repository.py   запросы к базе
└── service.py      правила парковки
migrations/         миграции Alembic
tests/              тесты pytest
```

- **Слои:** сервис отвечает за правила, репозиторий — за работу с базой.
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

## Тесты

```powershell
python -m pytest
python -m ruff check .
```
