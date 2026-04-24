import logging
from datetime import datetime, timezone
from pathlib import Path

from app.config import settings

logger = logging.getLogger("supervisor.memory")


def _path(filename: str) -> Path:
    return Path(settings.memory_palace_dir) / filename


async def read_context(skill: str) -> str:
    """Return combined content of global.md + {skill}.md."""
    parts: list[str] = []
    for fname in ("global.md", f"{skill}.md"):
        p = _path(fname)
        if p.exists():
            try:
                parts.append(p.read_text(encoding="utf-8"))
            except OSError as exc:
                logger.warning("Cannot read %s: %s", p, exc)
    return "\n\n".join(parts)


async def append_result(skill: str, task_code: str, summary: str) -> None:
    """Append timestamped result entry to {skill}.md."""
    p = _path(f"{skill}.md")
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
        entry = f"\n## {task_code} — {ts}\n{summary}\n"
        with open(p, "a", encoding="utf-8") as f:
            f.write(entry)
    except OSError as exc:
        logger.error("Cannot write memory for %s: %s", skill, exc)
