"""Обёртка для вызова MCP-инструментов через JSON-RPC (Apify MCP)."""

from __future__ import annotations

import json
import logging
from typing import Any

import httpx

from services.exceptions import MCPError, MCPToolExecutionError, MCPToolNotFoundError

logger = logging.getLogger(__name__)

# JSON-RPC 2.0 constant
JSONRPC_VERSION = "2.0"


class MCPToolbox:
    """Клиент для вызова инструментов MCP-сервера через JSON-RPC."""

    def __init__(
        self,
        server_url: str,
        api_token: str = "",
        timeout: int = 120,
        verify_ssl: bool = False,
    ):
        # Убираем query-параметры (напр. ?tools=...), они не нужны для JSON-RPC
        if "?" in server_url:
            server_url = server_url.split("?", 1)[0]
        self._server_url = server_url.rstrip("/")
        self._api_token = api_token
        self._timeout = timeout
        self._verify_ssl = verify_ssl
        self._client: httpx.AsyncClient | None = None
        self._tools: list[dict[str, Any]] | None = None
        self._request_id: int = 0

    def _next_id(self) -> int:
        self._request_id += 1
        return self._request_id

    async def _ensure_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                timeout=httpx.Timeout(connect=10.0, read=self._timeout, write=10.0, pool=10.0),
                follow_redirects=True,
                verify=self._verify_ssl,
            )
        return self._client

    def _build_headers(self) -> dict[str, str]:
        headers: dict[str, str] = {"Content-Type": "application/json"}
        if self._api_token:
            headers["Authorization"] = f"Bearer {self._api_token}"
        return headers

    async def _jsonrpc_request(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        """Отправить JSON-RPC запрос и вернуть parsed response."""
        client = await self._ensure_client()
        request_id = self._next_id()
        payload: dict[str, Any] = {
            "jsonrpc": JSONRPC_VERSION,
            "id": request_id,
            "method": method,
        }
        if params is not None:
            payload["params"] = params

        try:
            resp = await client.post(
                self._server_url,
                json=payload,
                headers=self._build_headers(),
                timeout=self._timeout,
            )
            resp.raise_for_status()
            data = resp.json()

            # Validate JSON-RPC response
            if "error" in data:
                err = data["error"]
                code = err.get("code", -1)
                message = err.get("message", "Unknown error")
                logger.error("[MCP] JSON-RPC error for '%s': [%d] %s", method, code, message)
                raise MCPError(f"JSON-RPC error [{code}]: {message}")

            return data
        except httpx.HTTPStatusError as e:
            logger.warning("[MCP] HTTP error for '%s': %d", method, e.response.status_code)
            raise
        except Exception as e:
            logger.error("[MCP] Request error for '%s': %s", method, e)
            raise

    async def list_tools(self) -> list[dict[str, Any]]:
        """Получить список доступных MCP-инструментов."""
        if self._tools is not None:
            return self._tools

        try:
            data = await self._jsonrpc_request("tools/list")
            result = data.get("result", {})
            self._tools = result.get("tools", [])
            logger.info("[MCP] Загружено %d инструментов", len(self._tools))
            return self._tools
        except httpx.HTTPStatusError as e:
            logger.warning("[MCP] Не удалось получить список инструментов: %s", e)
            self._tools = []
            return []
        except Exception as e:
            logger.warning("[MCP] Ошибка получения списка инструментов: %s", e)
            self._tools = []
            return []

    async def call_tool(self, tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
        """Вызвать MCP-инструмент с указанными аргументами."""
        params: dict[str, Any] = {"name": tool_name}
        if arguments:
            params["arguments"] = arguments

        try:
            data = await self._jsonrpc_request("tools/call", params)
            result = data.get("result", {})
            logger.info("[MCP] Инструмент '%s' выполнен успешно", tool_name)
            return result

        except MCPToolNotFoundError:
            raise
        except httpx.HTTPStatusError as e:
            status = e.response.status_code
            logger.error("[MCP] HTTP error при вызове '%s': %d", tool_name, status)
            if status == 404:
                raise MCPToolNotFoundError(f"Инструмент '{tool_name}' не найден") from e
            raise MCPToolExecutionError(f"Ошибка вызова инструмента '{tool_name}': {status}") from e
        except httpx.TimeoutException as e:
            logger.error("[MCP] Таймаут вызова '%s'", tool_name)
            raise MCPError(f"Таймаут вызова инструмента '{tool_name}'") from e
        except httpx.RequestError as e:
            logger.error("[MCP] Ошибка подключения к MCP-серверу: %s", e)
            raise MCPError(f"Не удалось подключиться к MCP-серверу: {e}") from e
        except Exception as e:
            logger.error("[MCP] Неожиданная ошибка при вызове '%s': %s", tool_name, e)
            raise MCPToolExecutionError(f"Ошибка выполнения инструмента '{tool_name}': {e}") from e

    async def close(self) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None
