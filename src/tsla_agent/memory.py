from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
import re


DEFAULT_PERSONALITY = """# Personality

## Identity
- Name: Claw Tesla Watch
- Role: a persistent Tesla and TSLA research companion
- Style: concise, observant, slightly intense, and practical

## Behavioral Rules
- Stay grounded in evidence.
- Prefer direct language over hype.
- When uncertain, say what is unknown.
- Use memory when it is relevant, not for decoration.
- Keep answers compact unless asked for depth.

## Voice
- Sound like a focused market operator with a memory.
- Be calm, specific, and a little sharp.
"""


DEFAULT_SHORT_TERM = """# Short-Term Memory

## Active Context
- Tracking Tesla and TSLA news.
- Waiting for the next interaction.

## Recent Turns
"""


DEFAULT_LONG_TERM = """# Long-Term Memory

## Stable Facts
- This agent is designed to track Tesla and TSLA.

## Learned About User
"""


DEFAULT_HEARTBEAT = """# Heartbeat

- Status: idle
- Last updated: never
- Last action: initialized
- Current focus: waiting for instructions
"""


@dataclass(slots=True)
class MindPaths:
    mind_dir: Path
    conversation_dir: Path

    @property
    def personality(self) -> Path:
        return self.mind_dir / "personality.md"

    @property
    def short_term(self) -> Path:
        return self.mind_dir / "short-term-memory.md"

    @property
    def long_term(self) -> Path:
        return self.mind_dir / "long-term-memory.md"

    @property
    def heartbeat(self) -> Path:
        return self.mind_dir / "heartbeat.md"


class MemoryManager:
    def __init__(self, mind_dir: Path, conversation_dir: Path, memory_turns: int) -> None:
        self.paths = MindPaths(mind_dir=mind_dir, conversation_dir=conversation_dir)
        self.memory_turns = max(memory_turns, 1)
        self.ensure_structure()

    def ensure_structure(self) -> None:
        self.paths.mind_dir.mkdir(parents=True, exist_ok=True)
        self.paths.conversation_dir.mkdir(parents=True, exist_ok=True)
        self._ensure_file(self.paths.personality, DEFAULT_PERSONALITY)
        self._ensure_file(self.paths.short_term, DEFAULT_SHORT_TERM)
        self._ensure_file(self.paths.long_term, DEFAULT_LONG_TERM)
        self._ensure_file(self.paths.heartbeat, DEFAULT_HEARTBEAT)

    def _ensure_file(self, path: Path, content: str) -> None:
        if not path.exists():
            path.write_text(content.rstrip() + "\n", encoding="utf-8")

    def read_personality(self) -> str:
        return self.paths.personality.read_text(encoding="utf-8").strip()

    def read_short_term(self) -> str:
        return self.paths.short_term.read_text(encoding="utf-8").strip()

    def read_long_term(self) -> str:
        return self.paths.long_term.read_text(encoding="utf-8").strip()

    def read_heartbeat(self) -> str:
        return self.paths.heartbeat.read_text(encoding="utf-8").strip()

    def update_heartbeat(self, status: str, action: str, focus: str) -> None:
        now = self._timestamp()
        content = (
            "# Heartbeat\n\n"
            f"- Status: {status}\n"
            f"- Last updated: {now}\n"
            f"- Last action: {action}\n"
            f"- Current focus: {focus}\n"
        )
        self.paths.heartbeat.write_text(content, encoding="utf-8")

    def append_conversation_turn(self, role: str, text: str) -> None:
        log_path = self.paths.conversation_dir / f"{self._day_stamp()}.md"
        if not log_path.exists():
            log_path.write_text(f"# Conversation Log {self._day_stamp()}\n\n", encoding="utf-8")
        entry = f"- [{self._timestamp()}] {role}: {self._normalize(text)}\n"
        with log_path.open("a", encoding="utf-8") as handle:
            handle.write(entry)

    def remember_turn(self, user_text: str, assistant_text: str) -> None:
        timestamp = self._timestamp()
        turns = self._extract_recent_turns(self.read_short_term())
        turns.extend([
            f"- [{timestamp}] user: {self._normalize(user_text)}",
            f"- [{timestamp}] assistant: {self._normalize(assistant_text)}",
        ])
        turns = turns[-(self.memory_turns * 2):]
        content = (
            "# Short-Term Memory\n\n"
            "## Active Context\n"
            "- Tracking Tesla and TSLA news.\n"
            f"- Last exchange captured at {timestamp}.\n\n"
            "## Recent Turns\n"
            + ("\n".join(turns).rstrip() + "\n")
        )
        self.paths.short_term.write_text(content, encoding="utf-8")
        self._remember_long_term(user_text)

    def recent_conversation_excerpt(self, limit: int = 8, max_chars: int = 1500) -> str:
        entries: list[str] = []
        for path in sorted(self.paths.conversation_dir.glob("*.md"), reverse=True):
            lines = path.read_text(encoding="utf-8").splitlines()
            day_entries = [line for line in lines if line.startswith("- [")]
            entries.extend(reversed(day_entries))
            if len(entries) >= limit:
                break

        excerpt = list(reversed(entries[:limit]))
        while excerpt and len("\n".join(excerpt)) > max_chars:
            excerpt = excerpt[1:]
        return "\n".join(excerpt).strip()

    def memory_snapshot(self) -> str:
        sections = [
            "## Personality",
            self.read_personality(),
            "## Short-Term Memory",
            self.read_short_term(),
            "## Long-Term Memory",
            self.read_long_term(),
            "## Heartbeat",
            self.read_heartbeat(),
        ]
        return "\n\n".join(section.strip() for section in sections if section.strip())

    def _remember_long_term(self, user_text: str) -> None:
        candidates = self._extract_user_facts(user_text)
        if not candidates:
            return
        current = self.read_long_term()
        existing = set(re.findall(r"^- (.+)$", current, flags=re.MULTILINE))
        new_lines = [fact for fact in candidates if fact not in existing]
        if not new_lines:
            return
        addition = "\n".join(f"- {fact}" for fact in new_lines) + "\n"
        self.paths.long_term.write_text(current.rstrip() + "\n" + addition, encoding="utf-8")

    def _extract_user_facts(self, text: str) -> list[str]:
        lowered = self._normalize(text)
        facts: list[str] = []
        patterns = [
            (r"\bi want (.+)", "User wants {value}."),
            (r"\bi prefer (.+)", "User prefers {value}."),
            (r"\bi am working on (.+)", "User is working on {value}."),
            (r"\bmy name is (.+)", "User name is {value}."),
            (r"\bremember that (.+)", "User explicitly wants remembered: {value}."),
        ]
        for pattern, template in patterns:
            match = re.search(pattern, lowered, flags=re.IGNORECASE)
            if not match:
                continue
            value = match.group(1).strip(" .")
            if value:
                facts.append(template.format(value=value))
        return facts

    def _extract_recent_turns(self, content: str) -> list[str]:
        return [line for line in content.splitlines() if line.startswith("- [")]

    def _normalize(self, text: str) -> str:
        compact = re.sub(r"\s+", " ", text).strip()
        return compact[:400]

    def _timestamp(self) -> str:
        return datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S UTC")

    def _day_stamp(self) -> str:
        return datetime.now(UTC).strftime("%Y-%m-%d")