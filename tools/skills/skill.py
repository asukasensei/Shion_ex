from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass
class Skill:
    name: str
    description: str
    path: str
    entry: str | None


class SkillRegistry:
    def __init__(self) -> None:
        self._skills: dict[str, Skill] = {}
        self.errors: list[dict[str, str]] = []

    def load_all(self, root: str) -> list[Skill]:
        self._skills.clear()
        self.errors.clear()
        root_path = Path(root).resolve()
        if not root_path.exists() or not root_path.is_dir():
            return []

        for child in sorted(root_path.iterdir(), key=lambda item: item.name.lower()):
            if not child.is_dir():
                continue
            try:
                skill_file = _find_skill_file(child)
                if skill_file is None:
                    continue
                skill = _load_skill(child, skill_file)
                self._skills[skill.name.lower()] = skill
            except Exception as error:
                self.errors.append({"path": str(child), "error": str(error)})
                continue
        return self.list()

    def list(self) -> list[Skill]:
        return list(self._skills.values())

    def get(self, name: str) -> Skill | None:
        return self._skills.get(str(name or "").strip().lower())


def _find_skill_file(path: Path) -> Path | None:
    for filename in ("skill.md", "SKILL.md", "Skill.md"):
        candidate = path / filename
        if candidate.exists() and candidate.is_file():
            return candidate
    return None


def _load_skill(directory: Path, skill_file: Path) -> Skill:
    text = skill_file.read_text(encoding="utf-8")
    meta, body = _parse_front_matter(text)
    name = str(meta.get("name") or _first_heading(body) or directory.name).strip()
    description = str(meta.get("description") or _description_from_body(body)).strip()
    entry = meta.get("entry")
    if entry is not None:
        entry = str(entry).strip() or None
    if not name:
        raise ValueError("skill name is empty")
    return Skill(name=name, description=description, path=str(directory.resolve()), entry=entry)


def _parse_front_matter(text: str) -> tuple[dict[str, Any], str]:
    if not text.startswith("---"):
        return {}, text
    match = re.match(r"^---\s*\n(.*?)\n---\s*\n?(.*)$", text, flags=re.DOTALL)
    if not match:
        return {}, text
    meta_text, body = match.groups()
    meta: dict[str, Any] = {}
    for line in meta_text.splitlines():
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        meta[key.strip()] = value.strip().strip("\"'")
    return meta, body


def _first_heading(text: str) -> str:
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("# "):
            return stripped[2:].strip()
    return ""


def _description_from_body(text: str) -> str:
    lines = [line.strip() for line in text.splitlines()]
    for line in lines:
        if not line or line.startswith("#"):
            continue
        lowered = line.lower()
        if lowered.startswith("description:"):
            return line.split(":", 1)[1].strip()
        return line
    return ""
