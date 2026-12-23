"""Глобальные долгоживущие компоненты приложения."""

from __future__ import annotations

import logging

from llm.gigachat_provider import GigaChatProvider
from services.mcp_toolbox import MCPToolbox
from services.task_service import TaskService
from utils.cache import TTLCache

_cache: TTLCache | None = None
_llm: GigaChatProvider | None = None
_mcp: MCPToolbox | None = None
_task_service: TaskService | None = None


def init_components() -> TaskService:
    """Инициализировать компоненты (вызывается один раз)."""
    global _cache, _llm, _mcp, _task_service

    if _task_service is not None:
        return _task_service

    from config.settings import get_settings

    settings = get_settings()

    _cache = TTLCache(default_ttl=settings.cache_ttl, max_size=1000)
    _llm = GigaChatProvider(settings)
    _mcp = MCPToolbox(
        server_url=settings.mcp_server_url,
        api_token=settings.apify_token,
        timeout=settings.mcp_timeout_seconds,
        verify_ssl=settings.verify_ssl,
    )
    _task_service = TaskService(
        llm_provider=_llm,
        cache=_cache,
        mcp_toolbox=_mcp,
        max_message_length=settings.max_message_length,
    )
    return _task_service


def get_chat_service() -> TaskService:
    """Получить TaskService. Если не инициализирован — инициализирует."""
    if _task_service is None:
        return init_components()
    return _task_service


async def shutdown_components() -> None:
    """Освободить ресурсы."""
    global _cache, _llm, _mcp

    if _llm:
        await _llm.close()
    if _mcp:
        await _mcp.close()
    if _cache:
        cleaned = _cache.cleanup()
        logging.info("Cleanup complete: removed %d expired entries", cleaned)
