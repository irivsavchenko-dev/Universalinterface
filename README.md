# Universal Interface — LLM + MCP

Универсальный интерфейс: задача пользователя → LLM (GigaChat) → MCP-инструменты → результат.

## Отличия от базового проекта

В отличие от базового чат-интерфейса, здесь пользователь передаёт **задачу на выполнение**, а не промпт. Система:

1. Анализирует задачу через LLM
2. Определяет, какой MCP-инструмент нужен
3. Формирует и выполняет вызов инструмента
4. Возвращает результат в понятном виде

## Возможности

- HTTP-эндпоинт для отправки задач
- Streamlit-интерфейс с отображением шагов и доступных инструментов
- Автоматическое обновление токена GigaChat (Basic Auth)
- Кэширование результатов (TTL 10 минут, max 1000 записей)
- Retry-логика с exponential backoff и классификацией ошибок
- Интеграция с MCP-сервером для вызова инструментов
- Fallback-ответ при недоступности LLM или MCP
- Логирование в консоль и файл с request ID

## Установка

### 1. Виртуальное окружение

```cmd
python -m venv .venv
.venv\Scripts\activate
```

### 2. Установка зависимостей

```cmd
pip install -r requirements.txt
```

### 3. Настройка GigaChat

1. Зайди на [developer.sber.ru](https://developer.sber.ru) → GigaChat API
2. Скопируй **Client ID** и **Auth Key**
3. Скопируй шаблон и заполни:

```cmd
copy .env.example .env
```

### 4. Настройка MCP-сервера

Укажи в `.env`:

```env
MCP_SERVER_URL=http://localhost:3001
MCP_TIMEOUT_SECONDS=120
```

MCP-сервер должен предоставлять два эндпоинта:

| Метод | Эндпоинт | Описание |
|---|---|---|
| `GET` | `/tools` | Список доступных инструментов |
| `POST` | `/call` | Вызов инструмента |

**Пример ответа `/tools`:**

```json
[
  {
    "name": "create_csv",
    "description": "Создать CSV-файл с данными"
  },
  {
    "name": "generate_report",
    "description": "Сформировать отчёт"
  }
]
```

**Пример запроса `/call`:**

```json
{
  "tool": "create_csv",
  "arguments": {
    "filename": "report.csv",
    "data": [...]
  }
}
```

**Пример ответа `/call`:**

```json
{
  "result": "Файл report.csv создан (150 записей)"
}
```

## Запуск

### 1. Сервер (FastAPI)

```cmd
python main.py
```

Сервер запустится на `http://0.0.0.0:8000`

### 2. Веб-интерфейс (Streamlit)

```cmd
streamlit run streamlit_app.py
```

Интерфейс откроется на `http://localhost:8501`

Позволяет:
- Описать задачу в текстовом поле
- Увидеть доступные MCP-инструменты в боковой панели
- Выполнить задачу и увидеть шаги выполнения
- Получить результат

## API

### POST /task

Отправить задачу и получить результат через LLM + MCP.

**Request:**
```json
{
  "task": "Создай отчёт по продажам за декабрь и сохрани в CSV"
}
```

**Response (200):**
```json
{
  "result": "Файл sales_report_dec.csv создан (1250 записей)",
  "steps": [
    "Выбран инструмент: generate_report",
    "Инструмент выполнен успешно"
  ],
  "cached": false,
  "fallback": false
}
```

**Response (200, из кеша):**
```json
{
  "result": "Файл sales_report_dec.csv создан (1250 записей)",
  "steps": [],
  "cached": true,
  "fallback": false
}
```

### GET /task/tools

Получить список доступных MCP-инструментов.

**Response (200):**
```json
{
  "tools": [
    {
      "name": "create_csv",
      "description": "Создать CSV-файл с данными"
    },
    {
      "name": "generate_report",
      "description": "Сформировать отчёт"
    }
  ]
}
```

### GET /health

Проверка работоспособности сервиса.

**Response (200):**
```json
{
  "status": "ok"
}
```

## Тесты

```cmd
pytest -v
```

## Логирование

Логи пишутся в:
- **Консоль** — INFO и выше
- **Файл** `logs/app.log` — DEBUG и выше (ротация по 5 МБ, 5 файлов)

Каждое сообщение содержит `request_id` (8 символов UUID) для трассировки запросов.

## Структура проекта

```
├── .env.example           ← шаблон настроек (заполнить и скопировать как .env)
├── .gitignore             ← .env исключён из репозитория
├── api/
│   ├── schemas.py         ← схемы запросов/ответов
│   └── task.py            ← HTTP-эндпоинт
├── config/
│   └── settings.py        ← настройки (pydantic-settings, читает .env)
├── llm/
│   ├── base_provider.py   ← абстрактный интерфейс LLM
│   └── gigachat_provider.py ← провайдер GigaChat (retry, fallback)
├── services/
│   ├── task_service.py    ← бизнес-логика (LLM + MCP)
│   ├── mcp_toolbox.py     ← обёртка для MCP-инструментов
│   ├── exceptions.py      ← доменные исключения
│   └── prompt_builder.py  ← формирование промпта
├── utils/
│   └── cache.py           ← TTL-кеш (max 1000 записей)
├── tests/
├── main.py                ← FastAPI сервер
├── streamlit_app.py       ← Streamlit веб-интерфейс
└── requirements.txt       ← зависимости
```

## Pipeline обработки задачи

```
HTTP Request (task)
    ↓
[1] Валидация (Pydantic + TaskService)
    ↓
[2] Кэш (TTLCache) — пропуск если есть
    ↓
[3] Загрузка списка MCP-инструментов
    ↓
[4] Prompt Builder (system + user + tools info)
    ↓
[5] LLM (GigaChat) — анализ задачи + выбор инструмента
    ↓
[6] MCP Tool Call — выполнение выбранного инструмента
    ↓
[7] Fallback при ошибке (не кэшируется)
    ↓
[8] Пост-обработка (очистка текста)
    ↓
[9] Запись в кэш (только успешные ответы)
    ↓
HTTP Response (result + steps)
```

## Retry-логика

При ошибках GigaChat выполняется до 3 попыток с exponential backoff:

| Код ошибки | Поведение |
|---|---|
| **4xx** (кроме 429) | Немедленный отказ, без повторов |
| **429** (Rate Limit) | Retry с задержкой 4s → 8s → 10s |
| **5xx** | Retry с задержкой 4s → 8s → 10s |
| **Timeout** | Retry с задержкой 4s → 8s → 10s |
| **Network error** | Retry с задержкой 4s → 8s → 10s |

## Конфигурация

### LLM

| Параметр | Значение | Описание |
|---|---|---|
| `GIGACHAT_MODEL` | `GigaChat` | Модель |
| `TEMPERATURE` | `0.7` | Температура генерации |
| `MAX_TOKENS` | `2000` | Макс. токенов в ответе |
| `CHAT_TIMEOUT_SECONDS` | `60` | Таймаут API-вызова |
| `REQUEST_TIMEOUT_SECONDS` | `120` | Глобальный таймаут |

### MCP

| Параметр | Значение | Описание |
|---|---|---|
| `MCP_SERVER_URL` | `http://localhost:3001` | URL MCP-сервера |
| `MCP_TIMEOUT_SECONDS` | `120` | Таймаут вызова инструмента |

### Кэширование

| Параметр | Значение | Описание |
|---|---|---|
| `CACHE_TTL` | `600` сек (10 мин) | Время жизни записи |
| `max_size` | `1000` | Максимум записей |

## Зависимости

| Пакет | Назначение |
|---|---|
| `fastapi` | Веб-фреймворк |
| `uvicorn` | ASGI-сервер |
| `pydantic` | Валидация данных |
| `pydantic-settings` | Конфигурация из .env |
| `httpx` | HTTP-клиент (LLM + MCP) |
| `streamlit` | Веб-интерфейс |
| `python-dotenv` | Загрузка .env |
| `pytest` | Тестирование |
| `pytest-asyncio` | Async-тесты |
| `ruff` | Линтер |
