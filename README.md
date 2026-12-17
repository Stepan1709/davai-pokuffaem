# Давай покуфаем

Сайт с рецептами: ежедневные подборки и предупреждения о блюдах, которые вам не подходят.
Проект в разработке: пока есть каркас приложения, регистрация, вход и выход.

## Запуск

Нужен Docker Desktop (или Docker Engine с Compose).

```bash
docker compose up --build
```

Сайт: http://localhost:8000, проверка готовности: http://localhost:8000/health.

## Разработка

Нужен [uv](https://docs.astral.sh/uv/). Тестам нужны PostgreSQL и Redis:

```bash
docker compose up -d db redis
uv sync
uv run pytest
uv run ruff format --check . && uv run ruff check . && uv run mypy src
```

Только быстрые тесты без внешних сервисов: `uv run pytest -m "not integration"`.

Настройки читаются из переменных окружения, пример в `.env.example`.

## Архитектура

Модульный монолит: серверные страницы на FastAPI, Jinja2 и HTMX, данные в PostgreSQL,
сессии и кэш в Redis. Фоновые задачи записываются в PostgreSQL одной транзакцией с данными
и выполняются отдельным процессом из того же образа (появится вместе с первыми задачами).

| Путь | Что там |
|---|---|
| `src/davai_pokuffaem/main.py` | сборка приложения |
| `src/davai_pokuffaem/core/` | общие части: сессии, CSRF, лимиты, логи, проверка готовности |
| `src/davai_pokuffaem/accounts/` | учётные записи и согласия |
| `src/davai_pokuffaem/web/` | страницы, шаблоны, стили |
| `migrations/` | миграции Alembic |
