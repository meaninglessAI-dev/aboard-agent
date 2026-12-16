"""Long-term memory store (v0.5, issue #24).

Human-readable first: one dated bullet per fact in a MEMORY.md the
owner can read, edit, and delete lines from in any text editor.
Aboard parses tolerantly and rewrites only the lines it manages;
deleting a line actually deletes it — there is no index or hidden
copy that outlives the file.

Format:
    # Aboard memory

    ## Facts
    - (2026-12-16) Prefers morning briefings at 08:00.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from aboard.connectors.google.store import aboard_home

HEADER = "# Aboard memory\n\nFacts Aboard remembers across channels. " \
         "Edit or delete lines freely.\n\n## Facts\n"
_BULLET = re.compile(r"^-\s+(?:\((\d{4}-\d{2}-\d{2})\)\s+)?(.+?)\s*$")
MAX_FACT_CHARS = 500


class MemoryError(Exception):
    pass


@dataclass
class Fact:
    text: str
    date: str | None = None

    def line(self) -> str:
        return f"- ({self.date}) {self.text}" if self.date else f"- {self.text}"


def memory_path() -> Path:
    override = os.environ.get("ABOARD_MEMORY_MD")
    return Path(override) if override else aboard_home() / "MEMORY.md"


class MemoryStore:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or memory_path()

    def _read_lines(self) -> list[str]:
        if not self.path.is_file():
            return []
        return self.path.read_text(encoding="utf-8").splitlines()

    def facts(self) -> list[Fact]:
        facts = []
        for line in self._read_lines():
            match = _BULLET.match(line)
            if match:
                facts.append(Fact(text=match.group(2), date=match.group(1)))
        return facts

    def add(self, text: str, today: str | None = None) -> Fact:
        text = " ".join(text.split())
        if not text:
            raise MemoryError("Nothing to remember.")
        if len(text) > MAX_FACT_CHARS:
            raise MemoryError(
                f"Fact too long ({len(text)} chars, max {MAX_FACT_CHARS}). "
                "Memory is for durable facts, not documents.")
        for fact in self.facts():
            if fact.text.lower() == text.lower():
                return fact  # dedupe: already remembered
        fact = Fact(text=text, date=today or date.today().isoformat())
        lines = self._read_lines()
        if not lines:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(HEADER + fact.line() + "\n",
                                 encoding="utf-8")
            return fact
        # Append after the last bullet, preserving owner edits elsewhere.
        last_bullet = max(
            (i for i, line in enumerate(lines) if _BULLET.match(line)),
            default=None)
        if last_bullet is None:
            lines += ["", "## Facts", fact.line()]
        else:
            lines.insert(last_bullet + 1, fact.line())
        self.path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return fact

    def forget(self, selector: str) -> Fact:
        """Forget by 1-based number (as listed) or matching text."""
        facts = self.facts()
        target: Fact | None = None
        if selector.isdigit():
            index = int(selector) - 1
            if 0 <= index < len(facts):
                target = facts[index]
        else:
            needle = selector.lower()
            matches = [f for f in facts if needle in f.text.lower()]
            if len(matches) > 1:
                raise MemoryError(
                    f"{len(matches)} facts match {selector!r}; "
                    "be more specific or use the number from "
                    "`aboard memory list`.")
            target = matches[0] if matches else None
        if target is None:
            raise MemoryError(f"No remembered fact matches {selector!r}.")
        lines = self._read_lines()
        removed = False
        kept = []
        for line in lines:
            match = _BULLET.match(line)
            if not removed and match and match.group(2) == target.text:
                removed = True
                continue
            kept.append(line)
        self.path.write_text("\n".join(kept) + "\n", encoding="utf-8")
        return target
