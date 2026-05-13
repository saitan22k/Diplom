# Poizon Store — Интернет-магазин с ИИ-агентом рекомендаций

Дипломный проект. Flask-приложение интернет-магазина кроссовок и одежды с интеллектуальным агентом рекомендаций.

## Быстрый старт

### 1. Установка зависимостей

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Настройка окружения

```bash
cp .env.example .env
# Открой .env и заполни SECRET_KEY и ANTHROPIC_API_KEY
```

Сгенерировать SECRET_KEY:
```bash
python -c "import secrets; print(secrets.token_hex(24))"
```

### 3. Инициализация базы данных

```bash
flask db upgrade
```

### 4. Создание администратора

```bash
flask create-admin
```

### 5. Запуск

```bash
python app.py
```

Открой в браузере: http://localhost:8090  
Админ-панель: http://localhost:8090/admin

---

## Структура проекта

```
├── app.py              # Основное приложение, роуты
├── models.py           # Модели базы данных
├── forms.py            # WTForms формы
├── .env.example        # Шаблон переменных окружения
├── requirements.txt    # Зависимости Python
├── static/             # CSS, JS, изображения
├── templates/          # Jinja2 шаблоны
│   ├── site/           # Публичный сайт
│   └── admin*.html     # Админ-панель
└── migrations/         # Alembic миграции БД
```

## Модели БД

| Модель | Описание |
|---|---|
| `Product` | Товар (бренд, модель, цена, категория) |
| `Photo` | Фото товара |
| `Size` | Размеры товара |
| `Cart` | Корзина (анонимная, по session_id) |
| `Order` | Заказ покупателя |
| `OrderItem` | Позиции заказа |
| `User` | Пользователь / администратор |
| `UserEvent` | **Поведение пользователя** — основа ИИ-агента |

## ИИ-агент рекомендаций

Агент работает на основе трёх уровней:

1. **Baseline** — случайные товары той же категории
2. **Content-based** — товары на основе истории просмотров сессии
3. **LLM-агент** — Anthropic Claude анализирует поведение и подбирает персональные рекомендации

Данные для агента собираются в таблице `UserEvent`:
- `view` — пользователь открыл страницу товара
- `cart` — добавил в корзину
- `purchase` — оформил заказ

## Требования

- Python 3.9+
- ANTHROPIC_API_KEY (получить на console.anthropic.com)
