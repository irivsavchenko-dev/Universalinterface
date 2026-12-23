from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    # GigaChat credentials
    gigachat_client_id: str = ""
    gigachat_auth_key: str = ""
    gigachat_scope: str = "GIGACHAT_API_PERS"

    # GigaChat API endpoints
    gigachat_api_url: str = "https://gigachat.devices.sberbank.ru/api/v1/chat/completions"
    gigachat_auth_url: str = "https://ngw.devices.sberbank.ru:9443/api/v2/oauth"

    # LLM model configuration
    gigachat_model: str = "GigaChat"
    temperature: float = 0.7
    max_tokens: int = 2000

    # Server
    host: str = "0.0.0.0"
    port: int = 8000

    # LLM request settings
    max_message_length: int = 1000
    chat_timeout_seconds: int = 60
    chat_max_retries: int = 3
    request_timeout_seconds: int = 120

    # HTTP client timeouts
    connect_timeout: float = 10.0
    read_timeout: float = 60.0
    write_timeout: float = 10.0
    pool_timeout: float = 10.0

    # Cache TTL in seconds (default 10 minutes)
    cache_ttl: int = 300

    # SSL verification (False for corporate proxy with self-signed certs)
    verify_ssl: bool = False

    # Streamlit API URL
    streamlit_api_url: str = "http://localhost:8000/task"

    # System prompt — instructions for the LLM on how to clarify and execute tasks
    system_prompt: str = (
        "Ты — универсальный ассистент-исполнитель. "
        "Пользователь ставит задачу, которую нужно выполнить с помощью инструментов (MCP-серверов). "
        "Твоя роль:\n"
        "1. Проанализировать задачу пользователя.\n"
        "2. Если задача недостаточно конкретна — задать уточняющие вопросы.\n"
        "3. Определить, какой MCP-инструмент нужен для выполнения.\n"
        "4. Сформировать корректный вызов инструмента с нужными параметрами.\n"
        "5. Выполнить вызов и вернуть результат пользователю в понятном виде.\n\n"
        "Отвечай на русском языке. Будь краток, но полон.\n"
    )

    # MCP / Apify configuration
    mcp_server_url: str = "http://localhost:3001"  # MCP server endpoint
    mcp_timeout_seconds: int = 120  # Timeout for MCP tool calls
    apify_token: str = ""  # Apify API token for Authorization header


@lru_cache
def get_settings() -> Settings:
    return Settings()
