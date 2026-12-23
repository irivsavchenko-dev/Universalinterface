"""Streamlit интерфейс для Universal Interface — задачи с MCP-инструментами."""

import httpx
import streamlit as st
from pydantic_settings import BaseSettings, SettingsConfigDict


class StreamlitSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )
    streamlit_api_url: str = "http://localhost:8000/task"


@st.cache_resource
def get_settings() -> StreamlitSettings:
    return StreamlitSettings()


def execute_task(task: str) -> dict:
    """Отправить запрос к FastAPI и получить результат."""
    settings = get_settings()
    try:
        resp = httpx.post(f"{settings.streamlit_api_url}", json={"task": task}, timeout=120)
        resp.raise_for_status()
        data = resp.json()
        return {
            "result": data.get("result", ""),
            "steps": data.get("steps", []),
            "cached": data.get("cached", False),
            "fallback": data.get("fallback", False),
        }
    except httpx.HTTPStatusError as e:
        try:
            detail = e.response.json().get("detail", "Неизвестная ошибка")
        except Exception:
            detail = e.response.text or "Неизвестная ошибка"
        return {"result": f"Ошибка сервера ({e.response.status_code}): {detail}", "steps": [], "cached": False, "fallback": True}
    except httpx.ConnectError:
        return {"result": "Не удалось подключиться к серверу. Убедись, что FastAPI запущен (python main.py).", "steps": [], "cached": False, "fallback": True}
    except Exception as e:
        return {"result": f"Ошибка: {e}", "steps": [], "cached": False, "fallback": True}


def list_mcp_tools() -> list[dict]:
    """Получить список доступных MCP-инструментов."""
    settings = get_settings()
    try:
        resp = httpx.get(f"{settings.streamlit_api_url.replace('/task', '')}/tools", timeout=30)
        resp.raise_for_status()
        data = resp.json()
        return data.get("tools", [])
    except Exception:
        return []


st.set_page_config(page_title="Universal Interface", page_icon="🚀", layout="wide")

st.title("🚀 Universal Interface")
st.caption("Универсальный интерфейс: задача -> LLM -> MCP-инструменты -> результат")

# ---- Sidebar: доступные инструменты ----
with st.sidebar:
    st.header("🔧 MCP-инструменты")
    tools = list_mcp_tools()
    if tools:
        for t in tools:
            st.markdown(f"**{t['name']}**")
            st.caption(t["description"])
    else:
        st.caption("Инструменты не загружены")

    st.divider()
    st.caption("API URL: http://localhost:8000/task")

# ---- Main area ----
col1, col2 = st.columns([3, 1])

with col1:
    task_input = st.text_area(
        "Опиши задачу",
        placeholder="Например: Создай отчёт по продажам за декабрь и сохрани в CSV",
        height=120,
    )

with col2:
    st.markdown("### Примеры задач")
    st.markdown("""
- Создай резервную копию базы данных
- Сформируй отчёт по продажам за Q4
- Проанализируй логи сервера за последнюю неделю
- Создай CSV-файл с данными пользователей
""")

col_btn, _ = st.columns([1, 3])
with col_btn:
    execute_btn = st.button("🚀 Выполнить задачу", type="primary", use_container_width=True)

st.divider()

if execute_btn:
    if not task_input.strip():
        st.warning("Пожалуйста, опиши задачу.")
    else:
        with st.spinner("Выполняю задачу..."):
            result_data = execute_task(task_input)

        # Steps
        if result_data.get("steps"):
            with st.expander("📋 Шаги выполнения", expanded=True):
                for i, step in enumerate(result_data["steps"], 1):
                    st.write(f"{i}. {step}")

        # Cached indicator
        if result_data.get("cached"):
            st.info("⚡ Ответ взят из кеша")

        # Result
        st.subheader("✅ Результат")
        st.markdown(result_data["result"])

        # Fallback indicator
        if result_data.get("fallback"):
            st.warning("⚠️ Это резервный ответ — основной сервис временно недоступен")
