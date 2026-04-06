from __future__ import annotations

import json
import os
import platform
import socket
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

try:
    import psutil
except ImportError:  # pragma: no cover - optional fallback
    psutil = None


def utc_timestamp() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S UTC")


def estimate_tokens(text: str) -> int:
    cleaned = text.strip()
    if not cleaned:
        return 0
    return max(1, len(cleaned) // 4)


class TelemetryLogger:
    def __init__(self, path: Path, enabled: bool = True, log_prompts: bool = False) -> None:
        self.path = path
        self.enabled = enabled
        self.log_prompts = log_prompts

    def system_snapshot(self) -> dict[str, Any]:
        snapshot: dict[str, Any] = {
            "hostname": socket.gethostname(),
            "platform": platform.platform(),
            "machine": platform.machine(),
            "python_version": platform.python_version(),
            "pid": os.getpid(),
            "cpu_count": os.cpu_count(),
        }

        if psutil is not None:
            try:
                process = psutil.Process(os.getpid())
                mem = process.memory_info()
                vm = psutil.virtual_memory()
                snapshot.update(
                    {
                        "process_rss_mb": round(mem.rss / (1024 * 1024), 2),
                        "process_vms_mb": round(mem.vms / (1024 * 1024), 2),
                        "system_total_memory_mb": round(vm.total / (1024 * 1024), 2),
                        "system_available_memory_mb": round(vm.available / (1024 * 1024), 2),
                        "system_memory_used_percent": round(float(vm.percent), 2),
                        "cpu_percent": round(float(psutil.cpu_percent(interval=None)), 2),
                    }
                )
            except Exception:
                pass

        return snapshot

    def record_event(self, event: dict[str, Any]) -> None:
        if not self.enabled:
            return

        payload = {
            "timestamp_utc": utc_timestamp(),
            **self.system_snapshot(),
            **event,
        }

        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(payload, ensure_ascii=False, default=str) + "\n")

    def summarize(self, max_events: int = 200) -> str:
        if not self.path.exists():
            return f"No telemetry log found at {self.path}."

        events: list[dict[str, Any]] = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                continue

        if not events:
            return f"No telemetry events recorded in {self.path}."

        events = events[-max_events:]
        success_count = sum(1 for event in events if event.get("success"))
        failure_count = len(events) - success_count

        durations = [float(event["duration_seconds"]) for event in events if event.get("duration_seconds") is not None]
        response_tokens = [int(event["response_tokens_estimate"]) for event in events if event.get("response_tokens_estimate") is not None]
        prompt_tokens = [int(event["prompt_tokens_estimate"]) for event in events if event.get("prompt_tokens_estimate") is not None]
        tokens_per_second = [float(event["tokens_per_second"]) for event in events if event.get("tokens_per_second")]
        rss_values = [float(event["process_rss_mb"]) for event in events if event.get("process_rss_mb") is not None]
        available_mem = [float(event["system_available_memory_mb"]) for event in events if event.get("system_available_memory_mb") is not None]

        backend_counts: dict[str, int] = {}
        for event in events:
            key = f"{event.get('actual_provider', event.get('provider', '?'))}:{event.get('actual_model', event.get('model', '?'))}"
            backend_counts[key] = backend_counts.get(key, 0) + 1

        lines = [
            f"Telemetry file: {self.path}",
            f"Events analysed: {len(events)}",
            f"Successes: {success_count}",
            f"Failures: {failure_count}",
        ]

        if durations:
            lines.append(f"Average latency: {sum(durations) / len(durations):.2f}s")
            lines.append(f"Max latency: {max(durations):.2f}s")
        if prompt_tokens:
            lines.append(f"Average prompt tokens (estimated): {sum(prompt_tokens) / len(prompt_tokens):.0f}")
        if response_tokens:
            lines.append(f"Average response tokens (estimated): {sum(response_tokens) / len(response_tokens):.0f}")
        if tokens_per_second:
            lines.append(f"Average tokens/sec: {sum(tokens_per_second) / len(tokens_per_second):.2f}")
        if rss_values:
            lines.append(f"Max process RSS: {max(rss_values):.2f} MB")
        if available_mem:
            lines.append(f"Minimum system available memory: {min(available_mem):.2f} MB")

        lines.append("Backends seen:")
        for backend, count in sorted(backend_counts.items(), key=lambda item: (-item[1], item[0])):
            lines.append(f"- {backend}: {count}")

        failures = [event for event in events if not event.get("success")]
        if failures:
            lines.append("Recent failures:")
            for event in failures[-3:]:
                lines.append(
                    f"- {event.get('timestamp_utc', '?')} | {event.get('actual_provider', event.get('provider', '?'))}:{event.get('actual_model', event.get('model', '?'))} | {event.get('error', 'unknown error')}"
                )

        return "\n".join(lines)
