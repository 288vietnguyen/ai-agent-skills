from app.services.skills.base import BaseSkill
from app.services.skills.vault import VaultSkill
from app.services.skills.terraform import TerraformSkill
from app.services.skills.gitlab import GitLabSkill

_CATALOG: dict[str, type[BaseSkill]] = {
    "vault": VaultSkill,
    "terraform": TerraformSkill,
    "gitlab": GitLabSkill,
}


def resolve_skill(category: str) -> BaseSkill | None:
    """Return a skill instance for the given category, or None if unknown."""
    cls = _CATALOG.get((category or "").lower().strip())
    return cls() if cls else None


def list_skills() -> list[str]:
    return list(_CATALOG.keys())
