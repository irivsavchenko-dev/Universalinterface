"""Task service — бизнес-логика обработки задач с MCP-инструментами."""

from __future__ import annotations

import json
import logging
import re
from typing import Any

from api.schemas import ToolInfo
from config.settings import get_settings
from llm.base_provider import BaseLLMProvider
from llm.gigachat_provider import FALLBACK_REPLY
from services.exceptions import AppError, LLMError, ValidationError
from services.mcp_toolbox import MCPToolbox
from services.prompt_builder import build_messages
from utils.cache import TTLCache, make_cache_key

logger = logging.getLogger(__name__)


class TaskService:
    """Сервис обработки задач с MCP-инструментами."""

    def __init__(
        self,
        llm_provider: BaseLLMProvider,
        cache: TTLCache,
        mcp_toolbox: MCPToolbox,
        max_message_length: int = 1000,
        fallback_reply: str = FALLBACK_REPLY,
    ) -> None:
        self._llm = llm_provider
        self._cache = cache
        self._mcp = mcp_toolbox
        self._max_length = max_message_length
        self._fallback_reply = fallback_reply

    # ------------------------------------------------------------------
    # Validation
    # ------------------------------------------------------------------
    def validate_message(self, message: str) -> str:
        """Валидация пользовательского сообщения."""
        if not message or not message.strip():
            raise ValidationError("Задача не может быть пустой")
        if len(message) > self._max_length:
            raise ValidationError(
                f"Задача слишком длинная (max {self._max_length} символов)"
            )
        return message.strip()

    # ------------------------------------------------------------------
    # Post-processing
    # ------------------------------------------------------------------
    @staticmethod
    def post_process(text: str) -> str:
        """Бережная очистка ответа от LLM."""
        text = re.sub(r"\n{3,}", "\n\n", text)
        text = text.strip()
        if not text:
            raise AppError("LLM вернул пустой ответ")
        return text

    # ------------------------------------------------------------------
    # MCP helpers
    # ------------------------------------------------------------------
    async def list_mcp_tools(self) -> list[ToolInfo]:
        """Получить список доступных MCP-инструментов."""
        tools_data = await self._mcp.list_tools()
        result = []
        for tool in tools_data:
            name = tool.get("name", "unknown")
            desc = tool.get("description", "")
            result.append(ToolInfo(name=name, description=desc))
        return result

    async def _execute_with_mcp(
        self, llm_instruction: str, context: dict[str, Any]
    ) -> tuple[str, list[str]]:
        """Выполнить вызов MCP-инструмента на основе инструкции LLM.

        Возвращает (результат, шаги).
        """
        steps: list[str] = []

        try:
            # LLM возвращает JSON: {"tool": "name", "arguments": {...}}
            parsed = json.loads(llm_instruction)
            tool_name = parsed.get("tool", "")
            arguments = parsed.get("arguments", {})

            if not tool_name:
                raise LLMError("LLM не указал имя инструмента")

            steps.append(f"Выбран инструмент: {tool_name}")
            logger.info("[Task] Вызов MCP-инструмента: %s", tool_name)

            result = await self._mcp.call_tool(tool_name, arguments)

            # Форматируем результат
            # Apify MCP возвращает result.content — массив объектов с полем "text"
            if isinstance(result, dict):
                content = result.get("content")
                if isinstance(content, list) and content:
                    # Собираем текст из всех элементов content
                    texts = []
                    for item in content:
                        if isinstance(item, dict):
                            text = item.get("text", "")
                            if text:
                                texts.append(text)
                        elif isinstance(item, str) and item:
                            texts.append(item)
                    if texts:
                        output = "\n\n".join(texts)
                    else:
                        output = json.dumps(result, ensure_ascii=False)
                else:
                    output = result.get("result", json.dumps(result, ensure_ascii=False))
            else:
                output = str(result)

            steps.append(f"Инструмент выполнен успешно")
            logger.info("[Task] Результат инструмента: %s", output[:200])
            return output, steps

        except json.JSONDecodeError:
            # LLM вернул не JSON — используем как текстовый ответ
            steps.append("LLM вернул текстовый ответ без вызова инструмента")
            return llm_instruction, steps
        except Exception as e:
            logger.error("[Task] Ошибка вызова MCP: %s", e)
            steps.append(f"Ошибка вызова инструмента: {e}")
            raise LLMError(f"Ошибка выполнения MCP-инструмента: {e}") from e

    # ------------------------------------------------------------------
    # Main entry point
    # ------------------------------------------------------------------
    async def execute_task(self, user_task: str) -> dict[str, Any]:
        """Обработать задачу пользователя."""
        logger.info(
            "[1/7] Задача: len=%d",
            len(user_task),
        )

        # 1. Валидация
        task = self.validate_message(user_task)
        logger.info("[2/7] Валидация пройдена: len=%d", len(task))

        # 2. Проверка кеша
        messages = build_messages(task)
        system_prompt = messages[0]["content"] if messages else ""
        cache_key = make_cache_key(
            task,
            model=self._llm.model_name,
            temperature=self._llm.temperature,
            system_prompt=system_prompt,
        )
        cached = self._cache.get(cache_key)
        if cached is not None:
            logger.info("[3/7] Cache HIT: len=%d", len(task))
            return {
                "reply": cached,
                "cached": True,
                "fallback": False,
                "steps": [],
            }
        logger.info("[3/7] Cache MISS: len=%d", len(task))

        # 3. Получаем список доступных инструментов
        tools = await self.list_mcp_tools()
        tools_info = "\n".join(f"- {t.name}: {t.description}" for t in tools)
        logger.info("[4/7] Доступные MCP-инструменты:\n%s", tools_info)

        # 4. Формируем расширенный промпт с информацией об инструментах
        enhanced_messages = messages.copy()
        enhanced_messages[0]["content"] = (
            system_prompt
            + "\n\nДоступные MCP-инструменты:\n"
            + tools_info
            + "\n\nЕсли задача требует выполнения, верни JSON: "
            + '{"tool": "имя_инструмента", "arguments": {"параметр": "значение"}}'
            + "\n\nЕсли задача не требует инструментов — просто ответь."
        )

        # 5. Вызов LLM с расширенным промптом
        logger.debug("[5/7] Промпт сформирован, вызов LLM...")
        llm_output: str
        try:
            llm_output = await self._llm.generate(enhanced_messages)
            logger.info(
                "[6/7] LLM вернул ответ: len=%d", len(llm_output)
            )
        except LLMError:
            logger.exception("[6/7] LLM вызов не удалён, fallback")
            llm_output = self._fallback_reply

        # 6. Попытка выполнить с MCP
        result_text: str
        steps: list[str]
        try:
            result_text, steps = await self._execute_with_mcp(llm_output, {"task": task})
        except LLMError:
            # LLM вернул fallback или не JSON — используем как есть
            result_text = llm_output
            steps = ["LLM вернул текстовый ответ"]

        # 7. Пост-обработка
        result_text = self.post_process(result_text)
        logger.info("[7/7] Пост-обработка завершена, ответ готов: len=%d", len(result_text))

        # Запись в кеш (только успешные ответы)
        if result_text != self._fallback_reply:
            self._cache.set(cache_key, result_text)
        else:
            logger.info("[7/7] Fallback-ответ не кэшируется")

        return {
            "reply": result_text,
            "cached": False,
            "fallback": (result_text == self._fallback_reply),
            "steps": steps,
        }
