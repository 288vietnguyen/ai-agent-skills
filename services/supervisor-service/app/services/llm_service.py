import logging

from app.config import settings

logger = logging.getLogger("supervisor.llm")

_PROMPT = """\
You are a DevSecOps orchestrator. Given a task and relevant prior memory, produce a concise \
execution context summary (under 200 words) that tells the {skill} subagent exactly what to \
do and what parameters to use.

Task name: {name}
Task description: {description}
Relevant memory:
{memory}
Skill: {skill}

Output ONLY the execution context summary. No preamble, no markdown headers."""


async def summarize_context(
    task_name: str,
    description: str,
    memory_ctx: str,
    skill_name: str,
) -> str:
    """Call LLM to produce execution context for the subagent.

    Falls back to a plain summary when no API key is configured.
    """
    if not settings.anthropic_api_key:
        logger.warning("No anthropic_api_key — using fallback context summary")
        return (
            f"Execute '{task_name}' using the {skill_name} skill. "
            f"Description: {description[:300] or '(none provided)'}. "
            "Follow task steps in order."
        )

    try:
        import anthropic  # type: ignore

        client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)
        prompt = _PROMPT.format(
            skill=skill_name,
            name=task_name,
            description=description or "(none)",
            memory=memory_ctx[:2000] if memory_ctx else "No prior context.",
        )
        msg = await client.messages.create(
            model=settings.anthropic_model,
            max_tokens=512,
            messages=[{"role": "user", "content": prompt}],
        )
        return msg.content[0].text.strip()
    except Exception as exc:
        logger.error("LLM call failed: %s — using fallback", exc)
        return (
            f"Execute '{task_name}' using the {skill_name} skill. "
            f"Description: {description[:300] or '(none)'}. "
            "Follow task steps in order."
        )
