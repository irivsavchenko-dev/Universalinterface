"""FastAPI application — Universal Interface с LLM + MCP-инструментами."""

import contextvars
import logging
import logging.handlers
import sys
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from api.task import router as task_router
from app_context import init_components, shutdown_components
from config.settings import get_settings
from services.exceptions import AppError, LLMError

# Context var для request ID
_request_id_var: contextvars.ContextVar[str] = contextvars.ContextVar(
    "request_id", default=""
)


def setup_logging() -> None:
    """Настроить логирование: файл + консоль. Импотентна — не дублирует обработчики."""
    root_logger = logging.getLogger()

    if root_logger.handlers:
        return

    log_dir = Path(__file__).parent / "logs"
    log_dir.mkdir(exist_ok=True)

    log_format = "%(asctime)s [%(levelname)s] %(name)s [%(request_id)s]: %(message)s"
    date_format = "%Y-%m-%d %H:%M:%S"

    class RequestIDFilter(logging.Filter):
        def filter(self, record: logging.LogRecord) -> bool:
            record.request_id = _request_id_var.get() or "-"
            return True

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(logging.Formatter(log_format, datefmt=date_format))
    console_handler.addFilter(RequestIDFilter())

    file_handler = logging.handlers.RotatingFileHandler(
        log_dir / "app.log",
        maxBytes=5 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8",
    )
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(logging.Formatter(log_format, datefmt=date_format))
    file_handler.addFilter(RequestIDFilter())

    root_logger.setLevel(logging.DEBUG)
    root_logger.addHandler(console_handler)
    root_logger.addHandler(file_handler)

    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Инициализация и очистка долгоживущих компонентов."""
    init_components()
    logging.info("Components initialized: cache (TTL=%ds, max=%d), LLM provider, MCP toolbox", 600, 1000)
    yield
    await shutdown_components()
    logging.info("Application shutdown complete")


app = FastAPI(
    title="Universal Interface — LLM + MCP",
    description="Универсальный интерфейс: задача пользователя -> LLM -> MCP-инструменты -> результат",
    version="1.0.0",
    lifespan=lifespan,
)


# ---- Middleware ----


@app.middleware("http")
async def request_id_middleware(request: Request, call_next):
    """Добавляет уникальный ID к каждому запросу."""
    request_id = str(uuid.uuid4())[:8]
    _request_id_var.set(request_id)
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    return response


app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---- Exception handlers ----


@app.exception_handler(AppError)
async def app_error_handler(request, exc: AppError):
    return JSONResponse(
        status_code=exc.http_status,
        content={"detail": str(exc), "error_code": exc.error_code},
    )


@app.exception_handler(LLMError)
async def llm_error_handler(request, exc: LLMError):
    return JSONResponse(
        status_code=exc.http_status,
        content={"detail": str(exc), "error_code": exc.error_code},
    )


# ---- Routers ----
app.include_router(task_router)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


# ---- Settings ----
setup_logging()

settings = get_settings()
logging.info(
    "Settings loaded: host=%s, port=%d, max_message_length=%d, mcp_server=%s",
    settings.host,
    settings.port,
    settings.max_message_length,
    settings.mcp_server_url,
)


if __name__ == "__main__":
    import uvicorn

    init_components()

    uvicorn.run(
        "main:app",
        host=settings.host,
        port=settings.port,
        reload=False,
    )
