# Давай покуфаем

Сайт с рецептами: ежедневные подборки и предупреждения о блюдах, которые вам не подходят.

## Разработка

Нужен [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run pytest
uv run ruff format --check . && uv run ruff check . && uv run mypy src
```
