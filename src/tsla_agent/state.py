from __future__ import annotations

import json
from pathlib import Path


def load_seen_ids(state_path: Path) -> set[str]:
    if not state_path.exists():
        return set()

    data = json.loads(state_path.read_text(encoding="utf-8"))
    return set(data.get("seen_story_ids", []))


def save_seen_ids(state_path: Path, story_ids: set[str]) -> None:
    state_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"seen_story_ids": sorted(story_ids)}
    state_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
