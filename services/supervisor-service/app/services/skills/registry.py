"""Action registry: tag combo → skill action definition.

Each action defines:
  - skill: skill name (vault, terraform, gitlab)
  - action: action identifier (create-vault-secret, read-vault-secret, ...)
  - skill_md: path to SKILL.md (relative to repo root) — supplies step names via "How to Use" section
  - handlers: ordered list of handler method names (matched to steps by step_order)
  - input_schema: field → description (used in LLM format prompt)

Step names shown to user come from SKILL.md "How to Use" section. Subagent dispatches by
step_order (not step_name), so step text is purely for display — handler order is what
binds steps to logic.
"""

from typing import TypedDict

from app.services.skills.skill_md import parse_how_to_use


class ActionDef(TypedDict):
    skill: str
    action: str
    skill_md: str
    handlers: list[str]
    input_schema: dict[str, str]


_ACTIONS: dict[frozenset, ActionDef] = {
    frozenset({"vault", "create"}): {
        "skill": "vault",
        "action": "create-vault-secret",
        "skill_md": "skills-md/vault-skills/create-vault-secret/SKILL.md",
        "handlers": ["_step_authenticate", "_step_write", "_step_verify"],
        "input_schema": {
            "mount": "KV2 mount name (e.g. kv2, secret)",
            "path": "secret path inside mount (e.g. dso/team/app)",
            "data": "JSON object of key-value pairs to store as secret",
        },
    },
    frozenset({"vault", "update"}): {
        "skill": "vault",
        "action": "update-vault-secret",
        "skill_md": "skills-md/vault-skills/update-vault-secret/SKILL.md",
        "handlers": ["_step_authenticate", "_step_write", "_step_verify"],
        "input_schema": {
            "mount": "KV2 mount name (e.g. kv2, secret)",
            "path": "secret path inside mount (e.g. dso/team/app)",
            "data": "JSON object with updated key-value pairs to overwrite",
        },
    },
    frozenset({"vault", "read"}): {
        "skill": "vault",
        "action": "read-vault-secret",
        "skill_md": "skills-md/vault-skills/read-vault-secret/SKILL.md",
        "handlers": ["_step_authenticate", "_step_read", "_step_verify"],
        "input_schema": {
            "mount": "KV2 mount name",
            "path": "secret path inside mount",
        },
    },
    frozenset({"vault", "delete"}): {
        "skill": "vault",
        "action": "delete-vault-secret",
        "skill_md": "skills-md/vault-skills/delete-vault-secret/SKILL.md",
        "handlers": ["_step_authenticate", "_step_delete", "_step_verify"],
        "input_schema": {
            "mount": "KV2 mount name",
            "path": "secret path inside mount",
        },
    },
    frozenset({"vault", "list"}): {
        "skill": "vault",
        "action": "list-vault-secrets",
        "skill_md": "skills-md/vault-skills/list-vault-secrets/SKILL.md",
        "handlers": ["_step_authenticate", "_step_list"],
        "input_schema": {
            "mount": "KV2 mount name",
            "path": "path prefix to list (empty string for root)",
        },
    },
    frozenset({"terraform", "apply"}): {
        "skill": "terraform",
        "action": "tf-apply",
        "skill_md": "skills-md/terraform-skills/apply-terraform-run/SKILL.md",
        "handlers": ["_step_init", "_step_validate", "_step_plan", "_step_apply"],
        "input_schema": {
            "workspace": "terraform workspace name",
            "target_resources": "list of resource addresses to target (optional)",
            "var_overrides": "object of variable overrides (optional)",
        },
    },
    frozenset({"terraform", "plan"}): {
        "skill": "terraform",
        "action": "tf-plan",
        "skill_md": "skills-md/terraform-skills/plan-terraform-workspace/SKILL.md",
        "handlers": ["_step_init", "_step_validate", "_step_plan"],
        "input_schema": {
            "workspace": "terraform workspace name",
            "var_overrides": "object of variable overrides (optional)",
        },
    },
}


# Reverse lookup: action name → action_def
_BY_ACTION_NAME = {a["action"]: a for a in _ACTIONS.values()}


def resolve_action(tags: list[str]) -> ActionDef | None:
    key = frozenset(t.lower() for t in tags)
    return _ACTIONS.get(key)


def find_action_by_name(action_name: str) -> ActionDef | None:
    return _BY_ACTION_NAME.get(action_name)


def get_step_names(action_def: ActionDef) -> list[str]:
    """Return step names for this action.

    Reads from SKILL.md "How to Use" section. Falls back to handler names if SKILL.md
    missing or section empty. Length must match action_def["handlers"].
    """
    md_steps = parse_how_to_use(action_def["skill_md"])
    handlers = action_def["handlers"]

    # Trim/pad to match handler count
    if len(md_steps) >= len(handlers):
        return md_steps[: len(handlers)]
    if md_steps:
        # Use what we have, pad with handler names
        return md_steps + [h.lstrip("_").replace("_", " ").title() for h in handlers[len(md_steps):]]
    # No SKILL.md steps — use handler names as fallback
    return [h.lstrip("_").replace("step_", "").replace("_", " ").title() for h in handlers]
