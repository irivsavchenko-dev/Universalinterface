"""API schemas для task-эндпоинта."""

from pydantic import BaseModel, Field


class TaskRequest(BaseModel):
    task: str = Field(
        ...,
        description="Задача пользователя, которую нужно выполнить с помощью MCP-инструментов",
        min_length=1,
        examples=["Создай отчёт по продажам за декабрь и сохрани в CSV"],
    )


class TaskResponse(BaseModel):
    result: str = Field(
        ...,
        description="Результат выполнения задачи",
    )
    steps: list[str] = Field(
        default=[],
        description="Описание шагов, которые были выполнены",
    )
    cached: bool = Field(
        default=False,
        description="Взят ли ответ из кеша",
    )
    fallback: bool = Field(
        default=False,
        description="Является ли ответ резервным сообщением",
    )


class ErrorResponse(BaseModel):
    detail: str


class ToolInfo(BaseModel):
    name: str = Field(..., description="Имя инструмента")
    description: str = Field(..., description="Описание инструмента")


class ToolsResponse(BaseModel):
    tools: list[ToolInfo] = Field(..., description="Список доступных MCP-инструментов")
