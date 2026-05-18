import json
import logging
import re

import httpx

from app.config import settings

logger = logging.getLogger("supervisor.llm")

# Per-skill input schemas — used in summarize_context fallback
_SKILL_INPUT_SCHEMA: dict[str, list[str]] = {
    "vault": [
        "operation (read|write|list|delete|policy)",
        "path (mount/subpath)",
        "secret_data_keys",
        "policy_name",
    ],
    "terraform": [
        "workspace",
        "target_resources",
        "var_overrides",
        "action (plan|apply|destroy)",
    ],
    "gitlab": [
        "project_path",
        "action (create_mr|tag|pipeline|protect_branch)",
        "ref",
        "target_branch",
    ],
}

_CONTEXT_PROMPT = """\
You are a DevSecOps orchestrator. Map the task below to the {skill} skill's required inputs.

Skill input schema for {skill}:
{skill_schema}

Task name: {name}
Task description: {description}
Task labels (raw): {labels_json}
Relevant memory:
{memory}

Produce a concise execution context (under 200 words) that explicitly maps each skill input to \
its value derived from the task labels/description. If a value is missing, note it. \
Output ONLY the context. No preamble, no markdown headers."""

_FORMAT_PROMPT = """\
/no_think
Extract structured data from the user input and return ONLY a valid JSON object.

Required fields (field_name: description):
{schema_fields}

User input:
{raw_input}

Rules:
- Return ONLY the JSON object, nothing else.
- No markdown, no code blocks, no explanation.
- All field names must exactly match the required fields above.
- If a field value is not present in the input, use null.
- For the "data" field, extract all key-value pairs from the input into a JSON object."""


# ── LLM callers ──────────────────────────────────────────────────────────────

async def _call_anthropic(prompt: str, max_tokens: int = 512) -> str:
    import anthropic  # type: ignore

    client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)
    msg = await client.messages.create(
        model=settings.anthropic_model,
        max_tokens=max_tokens,
        messages=[{"role": "user", "content": prompt}],
    )
    return msg.content[0].text.strip()


async def _call_custom(prompt: str, max_tokens: int = 512, json_mode: bool = False) -> str:
    payload: dict = {
        "model": settings.custom_llm_model,
        "messages": [{"role": "user", "content": prompt}],
        "stream": False,
        "max_tokens": max_tokens,
    }
    if json_mode:
        # llama.cpp grammar-constrained JSON output
        payload["response_format"] = {"type": "json_object"}
        # Disable Qwen3 thinking blocks (model outputs final answer directly to content)
        payload["chat_template_kwargs"] = {"enable_thinking": False}

    async with httpx.AsyncClient(timeout=120.0) as c:
        resp = await c.post(settings.custom_llm_endpoint, json=payload)
        resp.raise_for_status()
        msg = resp.json()["choices"][0]["message"]
        return (msg.get("content") or msg.get("reasoning_content") or "").strip()


async def _call_llm(prompt: str, max_tokens: int = 512, json_mode: bool = False) -> str:
    """Route to configured LLM provider. Raises if none configured."""
    provider = settings.llm_provider
    if provider == "anthropic" and settings.anthropic_api_key:
        return await _call_anthropic(prompt, max_tokens)
    if provider == "custom" and settings.custom_llm_endpoint:
        return await _call_custom(prompt, max_tokens, json_mode=json_mode)
    raise RuntimeError("No LLM provider configured")


def _parse_json_response(text: str) -> dict:
    """Extract first valid JSON object from LLM response.

    Handles markdown code blocks, leading thinking text, and trailing extra content.
    """
    original = text
    text = text.strip()

    # Strip markdown code fences
    text = re.sub(r'^```(?:json)?\s*', '', text)
    text = re.sub(r'\s*```$', '', text)
    text = text.strip()

    # Try strict parse
    try:
        result = json.loads(text)
        if isinstance(result, dict):
            return result
    except json.JSONDecodeError:
        pass

    # Find first '{' and use raw_decode to extract first balanced JSON object
    decoder = json.JSONDecoder()
    idx = 0
    while idx < len(text):
        brace = text.find('{', idx)
        if brace < 0:
            break
        try:
            obj, _ = decoder.raw_decode(text[brace:])
            if isinstance(obj, dict):
                return obj
        except json.JSONDecodeError:
            idx = brace + 1
            continue
        idx = brace + 1

    logger.error("Could not parse JSON from LLM response. Raw text:\n%s", original[:1000])
    raise ValueError(f"LLM did not return valid JSON object. First 200 chars: {original[:200]!r}")


def _fallback_context(task_name: str, skill_name: str, description: str, labels: dict) -> str:
    schema = _SKILL_INPUT_SCHEMA.get(skill_name, [])
    mapped = {k.split(" ")[0]: labels.get(k.split(" ")[0], "(not provided)") for k in schema}
    return (
        f"Execute '{task_name}' via {skill_name}. "
        f"Inputs: {mapped}. "
        f"{description[:200] or '(no description)'}"
    )


# ── Public API ────────────────────────────────────────────────────────────────

async def summarize_context(
    task_name: str,
    description: str,
    memory_ctx: str,
    skill_name: str,
    task_labels: dict | None = None,
) -> str:
    """Produce execution context summary for subagent. Falls back to plain text."""
    labels = task_labels or {}
    schema_lines = _SKILL_INPUT_SCHEMA.get(skill_name, ["(no schema defined)"])
    prompt = _CONTEXT_PROMPT.format(
        skill=skill_name,
        skill_schema="\n".join(f"  - {s}" for s in schema_lines),
        name=task_name,
        description=description or "(none)",
        labels_json=json.dumps(labels, indent=2) if labels else "{}",
        memory=memory_ctx[:2000] if memory_ctx else "No prior context.",
    )

    try:
        return await _call_llm(prompt, max_tokens=512)
    except RuntimeError:
        logger.warning("No LLM provider configured — using fallback context summary")
        return _fallback_context(task_name, skill_name, description, labels)
    except Exception as exc:
        logger.error("LLM summarize_context failed: %s — using fallback", exc)
        return _fallback_context(task_name, skill_name, description, labels)


async def format_skill_input(raw_input: str, action_def: dict) -> dict:
    """Ask LLM to parse raw user text into structured JSON matching action's input schema.

    Returns a dict with action injected as 'action' key.
    Falls back to empty dict on failure.
    """
    schema = action_def["input_schema"]
    prompt = _FORMAT_PROMPT.format(
        schema_fields="\n".join(f'  "{k}": {v}' for k, v in schema.items()),
        raw_input=raw_input or "(no description provided)",
    )

    try:
        raw_text = await _call_llm(prompt, max_tokens=512, json_mode=True)
        logger.info("format_skill_input raw LLM output:\n%s", raw_text[:1000])
        result = _parse_json_response(raw_text)
        result["action"] = action_def["action"]
        logger.info("format_skill_input → %s", json.dumps(result))
        return result
    except RuntimeError:
        logger.warning("No LLM — cannot format skill input, returning empty dict")
        return {"action": action_def["action"]}
    except Exception as exc:
        logger.error("format_skill_input failed: %s", exc)
        return {"action": action_def["action"]}
