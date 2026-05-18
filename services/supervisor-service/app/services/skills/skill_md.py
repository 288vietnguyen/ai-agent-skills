"""Parse SKILL.md files to extract steps from 'How to Use' section."""

import os
import re
from functools import lru_cache
from pathlib import Path

# REPO_ROOT env var set in container; local dev falls back to parents[5]
_env_root = os.environ.get("REPO_ROOT")
if _env_root:
    _REPO_ROOT = Path(_env_root)
else:
    _parents = Path(__file__).resolve().parents
    _REPO_ROOT = _parents[5] if len(_parents) > 5 else Path.cwd()


@lru_cache(maxsize=64)
def parse_how_to_use(skill_md_relpath: str) -> list[str]:
    """Read SKILL.md file and extract numbered steps under '## How to Use' section.

    Returns list of step text strings (one per numbered list item).
    Returns empty list if file or section not found.
    """
    md_path = _REPO_ROOT / skill_md_relpath
    if not md_path.exists():
        return []

    content = md_path.read_text(encoding="utf-8")

    # Locate "## How to Use" section (case-insensitive)
    match = re.search(r'^##\s+How to Use\s*$', content, re.MULTILINE | re.IGNORECASE)
    if not match:
        return []

    start = match.end()
    rest = content[start:]

    # Stop at next heading
    next_heading = re.search(r'^##\s+\S', rest, re.MULTILINE)
    section = rest[: next_heading.start()] if next_heading else rest

    # Extract numbered list items: "1. text", "2. text", etc.
    steps = []
    for line in section.splitlines():
        m = re.match(r'^\s*\d+\.\s+(.+?)\s*$', line)
        if m:
            steps.append(m.group(1).strip())
    return steps
