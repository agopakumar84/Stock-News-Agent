from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import requests

from .telemetry import TelemetryLogger, estimate_tokens


class LLMClient:
    def __init__(
        self,
        base_url: str,
        model: str,
        provider: str = "ollama",
        api_key: str = "",
        fallback_base_url: str = "",
        fallback_model: str = "",
        fallback_provider: str = "",
        fallback_api_key: str = "",
        telemetry_logger: TelemetryLogger | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.provider = provider.strip().lower() or "ollama"
        self.api_key = api_key
        self.telemetry = telemetry_logger or TelemetryLogger(Path("data/telemetry/llm_requests.jsonl"), enabled=False)
        self.fallback: LLMClient | None = None

        if fallback_provider and fallback_base_url and fallback_model:
            same_backend = (
                self.provider == fallback_provider.strip().lower()
                and self.base_url == fallback_base_url.rstrip("/")
                and self.model == fallback_model
            )
            if not same_backend:
                self.fallback = LLMClient(
                    fallback_base_url,
                    fallback_model,
                    provider=fallback_provider,
                    api_key=fallback_api_key,
                    telemetry_logger=self.telemetry,
                )

    def _extract_error_message(self, exc: requests.RequestException) -> str:
        details = ""
        response = getattr(exc, "response", None)
        if response is not None:
            try:
                details = response.json().get("error", "")
            except ValueError:
                details = response.text.strip()
        return details or str(exc)

    def _is_openai_compatible(self) -> bool:
        return self.provider in {"lmstudio", "openai"} or self.base_url.lower().endswith("/v1")

    def _openai_chat_url(self) -> str:
        if self.base_url.lower().endswith("/v1"):
            return f"{self.base_url}/chat/completions"
        return f"{self.base_url}/v1/chat/completions"

    def _generate_via_ollama(self, prompt: str, system: str | None = None) -> tuple[str, dict[str, Any]]:
        payload: dict[str, object] = {
            "model": self.model,
            "prompt": prompt,
            "stream": False,
        }
        if system:
            payload["system"] = system

        try:
            response = requests.post(
                f"{self.base_url}/api/generate",
                json=payload,
                timeout=180,
            )
            response.raise_for_status()
            data = response.json()
        except requests.RequestException as exc:
            message = self._extract_error_message(exc)
            raise RuntimeError(f"Ollama request failed: {message}") from exc

        response_text = str(data.get("response", "")).strip()
        prompt_eval_count = data.get("prompt_eval_count")
        eval_count = data.get("eval_count")
        eval_duration = data.get("eval_duration")
        tokens_per_second = None
        if isinstance(eval_count, int) and isinstance(eval_duration, int) and eval_duration > 0:
            tokens_per_second = round(eval_count / (eval_duration / 1_000_000_000), 2)

        metadata: dict[str, Any] = {
            "api_style": "ollama",
            "prompt_eval_count": prompt_eval_count,
            "eval_count": eval_count,
            "load_duration_seconds": round(data.get("load_duration", 0) / 1_000_000_000, 4) if data.get("load_duration") is not None else None,
            "prompt_eval_duration_seconds": round(data.get("prompt_eval_duration", 0) / 1_000_000_000, 4) if data.get("prompt_eval_duration") is not None else None,
            "eval_duration_seconds": round(eval_duration / 1_000_000_000, 4) if isinstance(eval_duration, int) else None,
            "total_duration_seconds_backend": round(data.get("total_duration", 0) / 1_000_000_000, 4) if data.get("total_duration") is not None else None,
            "tokens_per_second": tokens_per_second,
            "done_reason": data.get("done_reason"),
        }
        return response_text, metadata

    def _generate_via_chat_completions(self, prompt: str, system: str | None = None) -> tuple[str, dict[str, Any]]:
        messages: list[dict[str, str]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        payload: dict[str, object] = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "temperature": 0.2,
        }

        try:
            response = requests.post(
                self._openai_chat_url(),
                json=payload,
                headers=headers,
                timeout=180,
            )
            response.raise_for_status()
            data = response.json()
        except requests.RequestException as exc:
            message = self._extract_error_message(exc)
            raise RuntimeError(f"LLM request failed: {message}") from exc

        choices = data.get("choices", [])
        if not choices:
            return "", {"api_style": "chat_completions"}

        content = choices[0].get("message", {}).get("content", "")
        if isinstance(content, list):
            response_text = "".join(
                part.get("text", "") if isinstance(part, dict) else str(part)
                for part in content
            ).strip()
        else:
            response_text = str(content).strip()

        usage = data.get("usage", {})
        metadata = {
            "api_style": "chat_completions",
            "prompt_eval_count": usage.get("prompt_tokens"),
            "eval_count": usage.get("completion_tokens"),
            "total_tokens": usage.get("total_tokens"),
            "system_fingerprint": data.get("system_fingerprint"),
        }
        return response_text, metadata

    def _call_backend(self, prompt: str, system: str | None = None) -> tuple[str, dict[str, Any]]:
        if self._is_openai_compatible():
            return self._generate_via_chat_completions(prompt, system)
        return self._generate_via_ollama(prompt, system)

    def _backend_label(self) -> str:
        return f"{self.provider}:{self.model}@{self.base_url}"

    def _telemetry_base_event(self, prompt: str, system: str | None, request_label: str) -> dict[str, Any]:
        event: dict[str, Any] = {
            "event_type": "llm_generate",
            "request_label": request_label,
            "provider": self.provider,
            "model": self.model,
            "base_url": self.base_url,
            "prompt_chars": len(prompt),
            "system_chars": len(system or ""),
            "prompt_tokens_estimate": estimate_tokens(prompt) + estimate_tokens(system or ""),
            "fallback_configured": self.fallback is not None,
        }
        if self.telemetry.log_prompts:
            event["prompt_preview"] = prompt[:500]
            if system:
                event["system_preview"] = system[:500]
        return event

    def generate(self, prompt: str, system: str | None = None, request_label: str = "generate") -> str:
        base_event = self._telemetry_base_event(prompt, system, request_label)
        started = time.perf_counter()

        try:
            response_text, metadata = self._call_backend(prompt, system)
            duration = round(time.perf_counter() - started, 3)
            self.telemetry.record_event(
                {
                    **base_event,
                    **metadata,
                    "success": True,
                    "fallback_used": False,
                    "actual_provider": self.provider,
                    "actual_model": self.model,
                    "actual_base_url": self.base_url,
                    "duration_seconds": duration,
                    "response_chars": len(response_text),
                    "response_tokens_estimate": estimate_tokens(response_text),
                }
            )
            return response_text
        except RuntimeError as primary_error:
            if self.fallback is None:
                self.telemetry.record_event(
                    {
                        **base_event,
                        "success": False,
                        "fallback_used": False,
                        "actual_provider": self.provider,
                        "actual_model": self.model,
                        "actual_base_url": self.base_url,
                        "duration_seconds": round(time.perf_counter() - started, 3),
                        "error": str(primary_error),
                    }
                )
                raise

            fallback_started = time.perf_counter()
            try:
                response_text, metadata = self.fallback._call_backend(prompt, system)
                self.telemetry.record_event(
                    {
                        **base_event,
                        **metadata,
                        "success": True,
                        "fallback_used": True,
                        "primary_error": str(primary_error),
                        "actual_provider": self.fallback.provider,
                        "actual_model": self.fallback.model,
                        "actual_base_url": self.fallback.base_url,
                        "duration_seconds": round(time.perf_counter() - started, 3),
                        "fallback_duration_seconds": round(time.perf_counter() - fallback_started, 3),
                        "response_chars": len(response_text),
                        "response_tokens_estimate": estimate_tokens(response_text),
                    }
                )
                return response_text
            except RuntimeError as fallback_error:
                self.telemetry.record_event(
                    {
                        **base_event,
                        "success": False,
                        "fallback_used": True,
                        "primary_error": str(primary_error),
                        "error": str(fallback_error),
                        "actual_provider": self.fallback.provider,
                        "actual_model": self.fallback.model,
                        "actual_base_url": self.fallback.base_url,
                        "duration_seconds": round(time.perf_counter() - started, 3),
                    }
                )
                raise RuntimeError(
                    f"Primary backend {self._backend_label()} failed: {primary_error}; "
                    f"backup backend {self.fallback._backend_label()} failed: {fallback_error}"
                ) from fallback_error


OllamaClient = LLMClient
