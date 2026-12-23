"""Task API endpoint — обработка задач через LLM + MCP-инструменты."""

import logging

from fastapi import APIRouter

from api.schemas import ErrorResponse, TaskRequest, TaskResponse, ToolsResponse
from app_context import get_chat_service
from services.exceptions import AppError, LLMError, ValidationError

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/task", tags=["task"])


@router.post("", response_model=TaskResponse, responses={422: {"model": ErrorResponse}})
async def task(task_req: TaskRequest) -> TaskResponse:
    """Обработать задачу пользователя через LLM и MCP-инструменты.

    Принимает задачу, анализирует через LLM, вызывает нужные MCP-инструменты
    и возвращает результат.
    """
    service = get_chat_service()
    try:
        return await service.execute_task(user_task=task_req.task)
    except ValidationError as e:
        logger.warning("Validation error: code=%s", e.error_code)
        raise
    except LLMError as e:
        logger.error("LLM error: code=%s", e.error_code)
        raise
    except AppError as e:
        logger.error("App error: code=%s", e.error_code)
        raise
    except Exception:
        logger.exception("Unexpected error in /task")
        raise


@router.get("/tools", response_model=ToolsResponse)
async def list_tools() -> ToolsResponse:
    """Получить список доступных MCP-инструментов."""
    service = get_chat_service()
    tools = await service.list_mcp_tools()
    return ToolsResponse(tools=tools)
