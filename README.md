# Давай покуфаем

Сайт с рецептами: ежедневные подборки и предупреждения о блюдах, которые вам не подходят.
Проект в разработке: пока есть каркас приложения, регистрация, вход и выход, подтверждение почты
и восстановление пароля, настройки сайта и роли в админке, справочник продуктов.

## Запуск

Нужен Docker Desktop (или Docker Engine с Compose).

```bash
docker compose up --build
```

Сайт: http://localhost:8000, проверка готовности: http://localhost:8000/health.
Письма локально никуда не уходят, они видны в Mailpit: http://localhost:58025.

Админка: http://localhost:8000/admin. Первого администратора назначают из консоли после
регистрации и подтверждения почты:

```bash
docker compose exec web python -m davai_pokuffaem.accounts.set_role you@example.com admin
```

## Справочник продуктов

Стартовый набор из 195 базовых продуктов:

    docker compose exec web python -m davai_pokuffaem.ingredients.import_csv --starter

Продукты попадают в очередь на проверку: администратор отмечает аллергены и подтверждает их
на странице `/admin/ingredients?pending=1`. До этого авторы их не видят. Теги в наборе
расставлены предварительно.

Свои таблицы загружаются на странице `/admin/ingredients/import`, там же образец CSV.

Пищевая ценность, плотность и вес штуки в стартовом наборе взяты из
[USDA FoodData Central](https://fdc.nal.usda.gov/), SR Legacy (2018), общественное достояние (CC0).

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
и выполняются отдельным процессом из того же образа.

| Путь | Что там |
|---|---|
| `src/davai_pokuffaem/main.py` | сборка приложения |
| `src/davai_pokuffaem/worker.py` | фоновый процесс |
| `src/davai_pokuffaem/core/` | общие части: сессии, CSRF, лимиты, очередь, письма, настройки сайта, журнал, логи, проверка готовности |
| `src/davai_pokuffaem/accounts/` | учётные записи, согласия и роли |
| `src/davai_pokuffaem/web/` | страницы, шаблоны, стили |
| `src/davai_pokuffaem/ingredients/` | справочник продуктов и перевод в граммы |
| `migrations/` | миграции Alembic |
