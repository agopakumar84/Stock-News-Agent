from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


load_dotenv()


def _env_flag(name: str, default: str = "0") -> bool:
    return os.getenv(name, default).strip().lower() in {"1", "true", "yes", "on"}


def _default_llm_base_url() -> str:
    return os.getenv("LLM_BASE_URL") or os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")


def _default_llm_model() -> str:
    return os.getenv("LLM_MODEL") or os.getenv("OLLAMA_MODEL", "gpt-oss:20b")


def _default_llm_provider() -> str:
    provider = os.getenv("LLM_PROVIDER", "").strip().lower()
    if provider:
        return provider

    normalized_base_url = _default_llm_base_url().rstrip("/").lower()
    if normalized_base_url.endswith("/v1") or ":1234" in normalized_base_url:
        return "lmstudio"
    return "ollama"


def _default_backup_llm_provider() -> str:
    return os.getenv("BACKUP_LLM_PROVIDER", "").strip().lower()


def _default_backup_llm_base_url() -> str:
    return os.getenv("BACKUP_LLM_BASE_URL", "")


def _default_backup_llm_model() -> str:
    return os.getenv("BACKUP_LLM_MODEL", "")


def _default_llm_telemetry_path() -> Path:
    return Path(os.getenv("LLM_TELEMETRY_PATH", "data/telemetry/llm_requests.jsonl"))


@dataclass(slots=True)
class Settings:
    llm_base_url: str = _default_llm_base_url()
    llm_model: str = _default_llm_model()
    llm_provider: str = _default_llm_provider()
    llm_api_key: str = os.getenv("LLM_API_KEY", "")
    backup_llm_provider: str = _default_backup_llm_provider()
    backup_llm_base_url: str = _default_backup_llm_base_url()
    backup_llm_model: str = _default_backup_llm_model()
    backup_llm_api_key: str = os.getenv("BACKUP_LLM_API_KEY", "")
    llm_telemetry_enabled: bool = _env_flag("LLM_TELEMETRY_ENABLED", "1")
    llm_telemetry_path: Path = _default_llm_telemetry_path()
    llm_telemetry_log_prompts: bool = _env_flag("LLM_TELEMETRY_LOG_PROMPTS", "0")
    telegram_bot_token: str = os.getenv("TELEGRAM_BOT_TOKEN", "")
    telegram_chat_id: str = os.getenv("TELEGRAM_CHAT_ID", "")
    poll_interval_minutes: int = int(os.getenv("POLL_INTERVAL_MINUTES", "60"))
    news_limit: int = int(os.getenv("NEWS_LIMIT", "5"))
    memory_turns: int = int(os.getenv("MEMORY_TURNS", "12"))
    state_path: Path = Path(os.getenv("STATE_PATH", "data/state.json"))
    mind_dir: Path = Path(os.getenv("MIND_DIR", "mind"))
    conversation_dir: Path = Path(os.getenv("CONVERSATION_DIR", "data/conversations"))


def get_settings() -> Settings:
    return Settings()
