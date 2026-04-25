"""Action registry: tag combo → skill action definition with input schema and steps."""

from typing import TypedDict


class ActionDef(TypedDict):
    skill: str
    action: str
    input_schema: dict[str, str]   # field → description (used in LLM prompt)
    steps: list[str]


_ACTIONS: dict[frozenset, ActionDef] = {
    frozenset({"vault", "create"}): {
        "skill": "vault",
        "action": "create-vault-secret",
        "input_schema": {
            "mount": "KV2 mount name (e.g. kv2, secret)",
            "path": "secret path inside mount (e.g. dso/team/app)",
            "data": "JSON object of key-value pairs to store as secret",
        },
        "steps": ["Authenticate", "Write Secret", "Verify"],
    },
    frozenset({"vault", "read"}): {
        "skill": "vault",
        "action": "read-vault-secret",
        "input_schema": {
            "mount": "KV2 mount name",
            "path": "secret path inside mount",
        },
        "steps": ["Authenticate", "Read Secret", "Verify"],
    },
    frozenset({"vault", "delete"}): {
        "skill": "vault",
        "action": "delete-vault-secret",
        "input_schema": {
            "mount": "KV2 mount name",
            "path": "secret path inside mount",
        },
        "steps": ["Authenticate", "Delete Secret", "Verify"],
    },
    frozenset({"vault", "list"}): {
        "skill": "vault",
        "action": "list-vault-secrets",
        "input_schema": {
            "mount": "KV2 mount name",
            "path": "path prefix to list (empty string for root)",
        },
        "steps": ["Authenticate", "List Secrets"],
    },
    frozenset({"terraform", "apply"}): {
        "skill": "terraform",
        "action": "tf-apply",
        "input_schema": {
            "workspace": "terraform workspace name",
            "target_resources": "list of resource addresses to target (optional, empty list = all)",
            "var_overrides": "object of variable overrides (optional)",
        },
        "steps": ["Init", "Validate", "Plan", "Apply"],
    },
    frozenset({"terraform", "plan"}): {
        "skill": "terraform",
        "action": "tf-plan",
        "input_schema": {
            "workspace": "terraform workspace name",
            "var_overrides": "object of variable overrides (optional)",
        },
        "steps": ["Init", "Validate", "Plan"],
    },
    frozenset({"gitlab", "create_mr"}): {
        "skill": "gitlab",
        "action": "create-mr",
        "input_schema": {
            "project_path": "GitLab project path (e.g. group/repo)",
            "source_branch": "source branch name",
            "target_branch": "target branch name (default: main)",
            "title": "MR title",
        },
        "steps": ["Authenticate", "Create MR", "Verify"],
    },
    frozenset({"gitlab", "tag"}): {
        "skill": "gitlab",
        "action": "create-tag",
        "input_schema": {
            "project_path": "GitLab project path",
            "tag_name": "tag name (e.g. v1.2.3)",
            "ref": "branch or commit SHA to tag",
        },
        "steps": ["Authenticate", "Create Tag", "Verify"],
    },
}


def resolve_action(tags: list[str]) -> ActionDef | None:
    key = frozenset(t.lower() for t in tags)
    return _ACTIONS.get(key)
