from __future__ import annotations

import json
import textwrap
import time
from pathlib import Path

from .config import Settings
from .memory import MemoryManager
from .models import NewsItem
from .news import fetch_news
from .ollama_client import LLMClient
from .state import load_seen_ids, save_seen_ids
from .telemetry import TelemetryLogger
from .telegram import send_telegram_message


BASE_SYSTEM_PROMPT = (
    "You are a persistent Tesla and TSLA research agent. "
    "Use the editable personality and memory files as operating context. "
    "Be consistent across conversations, but do not invent facts."
)


class TSLANewsAgent:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        telemetry = TelemetryLogger(
            settings.llm_telemetry_path,
            enabled=settings.llm_telemetry_enabled,
            log_prompts=settings.llm_telemetry_log_prompts,
        )
        self.llm = LLMClient(
            settings.llm_base_url,
            settings.llm_model,
            provider=settings.llm_provider,
            api_key=settings.llm_api_key,
            fallback_base_url=settings.backup_llm_base_url,
            fallback_model=settings.backup_llm_model,
            fallback_provider=settings.backup_llm_provider,
            fallback_api_key=settings.backup_llm_api_key,
            telemetry_logger=telemetry,
        )
        self.memory = MemoryManager(
            mind_dir=settings.mind_dir,
            conversation_dir=settings.conversation_dir,
            memory_turns=settings.memory_turns,
        )

    def _trim_for_prompt(self, text: str, max_chars: int) -> str:
        cleaned = text.strip()
        if len(cleaned) <= max_chars:
            return cleaned
        return cleaned[: max_chars - len("\n\n[truncated for context]")].rstrip() + "\n\n[truncated for context]"

    def _system_prompt(self) -> str:
        return textwrap.dedent(
            f"""
            {BASE_SYSTEM_PROMPT}

            {self._trim_for_prompt(self.memory.read_personality(), 1500)}

            {self._trim_for_prompt(self.memory.read_long_term(), 1500)}

            {self._trim_for_prompt(self.memory.read_short_term(), 2000)}

            {self._trim_for_prompt(self.memory.read_heartbeat(), 500)}
            """
        ).strip()

    def _fallback_news_summary(self, news_items: list[NewsItem], error: str | None = None) -> str:
        if not news_items:
            return "No fresh TSLA or Tesla headlines were found in the current news scan."

        lines = ["TSLA news update:"]
        for item in news_items[: self.settings.news_limit]:
            lines.append(f"- {item.title} ({item.source}, {item.published})")
        lines.append("Market relevance: review the headlines above manually because the LLM summary step was unavailable.")
        if error:
            lines.append(f"LLM status: {error}")
        return "\n".join(lines)

    def _format_news_context(self, news_items: list[NewsItem]) -> str:
        lines = []
        for item in news_items[: self.settings.news_limit]:
            lines.append(f"- {item.title} | {item.source} | {item.published}")
        return "\n".join(lines)

    def summarize_news(self, news_items: list[NewsItem]) -> str:
        if not news_items:
            return "No fresh TSLA or Tesla headlines were found in the current news scan."

        self.memory.update_heartbeat("working", "summarizing news", "compressing fresh TSLA headlines")

        prompt = textwrap.dedent(
            f"""
            Summarize these TSLA and Tesla headlines.

            Requirements:
            - Start with a 1-line overall summary.
            - Then list 3 to 5 bullet points.
            - Mention the source when relevant.
            - End with one short line about likely market relevance.
            - Keep the tone factual, not promotional.

            Headlines:
            {self._format_news_context(news_items)}
            """
        ).strip()
        try:
            summary = self.llm.generate(
                prompt=prompt,
                system=self._system_prompt(),
                request_label="summarize_news",
            )
            self.memory.update_heartbeat("idle", "news summary complete", "waiting for next task")
            return summary
        except RuntimeError as exc:
            self.memory.update_heartbeat("degraded", "news summary fallback", str(exc))
            return self._fallback_news_summary(news_items, str(exc))

    def build_telegram_message(self, news_items: list[NewsItem]) -> str:
        summary = self.summarize_news(news_items)
        return f"TSLA hourly update\n\n{summary}"

    def _pending_telegram_path(self) -> Path:
        return self.settings.state_path.parent / "pending_telegram.json"

    def _load_pending_telegram_messages(self) -> list[str]:
        path = self._pending_telegram_path()
        if not path.exists():
            return []
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return []
        messages = payload.get("messages", [])
        return [str(message) for message in messages if str(message).strip()]

    def _save_pending_telegram_messages(self, messages: list[str]) -> None:
        path = self._pending_telegram_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"messages": messages}
        path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def _queue_telegram_message(self, message: str) -> None:
        pending = self._load_pending_telegram_messages()
        if message not in pending:
            pending.append(message)
            self._save_pending_telegram_messages(pending)

    def _flush_pending_telegram_messages(self) -> str:
        pending = self._load_pending_telegram_messages()
        if not pending or not self.settings.telegram_bot_token:
            return ""

        sent_count = 0
        remaining: list[str] = []
        last_error: Exception | None = None
        for message in pending:
            try:
                send_telegram_message(
                    self.settings.telegram_bot_token,
                    self.settings.telegram_chat_id,
                    message,
                )
                sent_count += 1
            except Exception as exc:
                remaining.append(message)
                last_error = exc
                break

        if remaining:
            remaining.extend(msg for msg in pending[sent_count + len(remaining):] if msg not in remaining)
            self._save_pending_telegram_messages(remaining)
            raise RuntimeError(f"Pending Telegram retry failed: {last_error}")

        self._save_pending_telegram_messages([])
        return f"Delivered {sent_count} pending Telegram update(s)."

    def send_current_telegram_update(self) -> str:
        if not self.settings.telegram_bot_token:
            raise ValueError("Telegram bot token is not configured.")

        self.memory.update_heartbeat("working", "send-current-telegram-update", "sending today's TSLA headlines")
        pending_status = ""
        try:
            pending_status = self._flush_pending_telegram_messages()
        except RuntimeError as exc:
            pending_status = str(exc)

        news_items = fetch_news()[: self.settings.news_limit]
        if not news_items:
            raise RuntimeError("No TSLA headlines were found for the Telegram update.")

        message = self.build_telegram_message(news_items)
        try:
            send_telegram_message(
                self.settings.telegram_bot_token,
                self.settings.telegram_chat_id,
                message,
            )
        except Exception as exc:
            self._queue_telegram_message(message)
            self.memory.update_heartbeat("degraded", "telegram send failed", str(exc))
            raise RuntimeError(f"Telegram delivery failed and the update was queued for retry: {exc}") from exc

        self.memory.update_heartbeat("idle", "telegram update sent", "waiting for the next TSLA change")
        if pending_status:
            return f"{pending_status}\nTelegram update sent successfully."
        return "Telegram update sent successfully."

    def run_once(self, send_telegram: bool = True) -> str:
        self.memory.update_heartbeat("working", "run-once", "scanning TSLA feeds")
        all_news = fetch_news()
        seen_ids = load_seen_ids(self.settings.state_path)
        fresh_news = [item for item in all_news if item.story_id not in seen_ids]

        summary = self.summarize_news(fresh_news[: self.settings.news_limit])
        telegram_status = ""

        if send_telegram and self.settings.telegram_bot_token:
            try:
                pending_status = self._flush_pending_telegram_messages()
                if pending_status:
                    telegram_status = pending_status
            except RuntimeError as exc:
                telegram_status = str(exc)
                self.memory.update_heartbeat("degraded", "telegram retry failed", str(exc))

        if fresh_news:
            seen_ids.update(item.story_id for item in fresh_news)
            save_seen_ids(self.settings.state_path, seen_ids)

            if send_telegram and self.settings.telegram_bot_token:
                message = self.build_telegram_message(fresh_news[: self.settings.news_limit])
                try:
                    send_telegram_message(
                        self.settings.telegram_bot_token,
                        self.settings.telegram_chat_id,
                        message,
                    )
                    telegram_status = (telegram_status + " " if telegram_status else "") + "Telegram delivery: sent."
                except Exception as exc:
                    self._queue_telegram_message(message)
                    self.memory.update_heartbeat("degraded", "telegram send failed", str(exc))
                    failure_status = f"Telegram delivery failed and was queued for retry: {exc}"
                    telegram_status = (telegram_status + " " if telegram_status else "") + failure_status
        elif send_telegram and self.settings.telegram_bot_token and not telegram_status:
            telegram_status = "Telegram skipped: no fresh TSLA headlines were found."

        self.memory.update_heartbeat("idle", "run-once complete", "watching for the next TSLA change")
        if telegram_status:
            return f"{summary}\n\n{telegram_status}"
        return summary

    def ask(self, question: str) -> str:
        self.memory.append_conversation_turn("user", question)
        self.memory.update_heartbeat("thinking", "answering question", question[:120])
        news_items = fetch_news()
        prompt = textwrap.dedent(
            f"""
            Answer the user's question using the local Ollama model.
            If the latest TSLA or Tesla headlines are relevant, use them as context.
            Respect the agent personality and memory.

            Latest headlines:
            {self._format_news_context(news_items)}

            Recent conversation excerpt:
            {self.memory.recent_conversation_excerpt(limit=6, max_chars=1200) or '- No recent conversation history.'}

            User question:
            {question}
            """
        ).strip()
        try:
            response = self.llm.generate(
                prompt=prompt,
                system=self._system_prompt(),
                request_label="ask",
            )
            self.memory.append_conversation_turn("assistant", response)
            self.memory.remember_turn(question, response)
            self.memory.update_heartbeat("idle", "question answered", "waiting for the next user message")
            return response
        except RuntimeError as exc:
            response = (
                f"The LLM backend is currently unavailable for question answering. {exc}\n\n"
                f"Latest TSLA headline context:\n{self._format_news_context(news_items)}"
            )
            self.memory.append_conversation_turn("assistant", response)
            self.memory.remember_turn(question, response)
            self.memory.update_heartbeat("degraded", "question fallback", str(exc))
            return response

    def init_mind(self) -> str:
        self.memory.ensure_structure()
        self.memory.update_heartbeat("idle", "mind initialized", "ready for conversation")
        return self.memory.memory_snapshot()

    def memory_status(self) -> str:
        return self.memory.memory_snapshot()

    def watch_forever(self) -> None:
        interval_seconds = max(self.settings.poll_interval_minutes, 1) * 60
        while True:
            print(self.run_once(send_telegram=True), flush=True)
            time.sleep(interval_seconds)
