"""Claude API access: structured JSON generation with optional server-side web search.

- Streaming + get_final_message() (long outputs, no HTTP timeouts)
- Adaptive thinking (always on for Claude Opus 5.5) and explicit effort
- output_config.format json_schema -> guaranteed-valid JSON
- Server-side refusal fallbacks ("default" routing)
- Every call is budget-guarded and recorded in the cost ledger
"""
from __future__ import annotations

import json
from typing import Any

from . import config, costs, db

FALLBACK_BETA = "server-side-fallback-2026-07-01"


class LLMError(RuntimeError):
    pass


def _client():
    import anthropic
    return anthropic.Anthropic()  # reads ANTHROPIC_API_KEY


def available() -> bool:
    return bool(config.secret("ANTHROPIC_API_KEY") or config.secret("ANTHROPIC_AUTH_TOKEN"))


def generate_json(system: str, prompt: str, schema: dict, *, model: str | None = None,
                  effort: str | None = None, web_search: bool = False, max_searches: int = 8,
                  max_tokens: int = 32000, est_usd: float = 0.5, video_id: str | None = None,
                  purpose: str = "llm") -> dict:
    """Return a dict that validates against `schema`."""
    model = model or config.get("llm.model", "claude-opus-5-5")
    effort = effort or config.get("llm.effort", "high")
    costs.guard(est_usd, purpose)
    client = _client()

    tools = []
    if web_search and config.get("llm.use_web_search", True):
        tools.append({"type": "web_search_20260318", "name": "web_search", "max_uses": max_searches})

    kwargs: dict[str, Any] = dict(
        model=model,
        max_tokens=max_tokens,
        # Stable system prompt first so it is cached across calls (prefix match).
        system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
        thinking={"type": "adaptive"},
        output_config={"effort": effort,
                       "format": {"type": "json_schema", "schema": schema}},
    )
    if tools:
        kwargs["tools"] = tools
    use_fallbacks = config.get("llm.refusal_fallbacks", True) and model in (
        "claude-opus-5-5", "claude-sonnet-5-5", "claude-fable-5-2")
    if use_fallbacks:
        kwargs["betas"] = [FALLBACK_BETA]
        kwargs["fallbacks"] = "default"

    messages: list[dict] = [{"role": "user", "content": prompt}]
    total_usd = 0.0
    for _ in range(4):  # pause_turn continuation for long server-tool turns
        try:
            if use_fallbacks:
                with client.beta.messages.stream(messages=messages, **kwargs) as stream:
                    msg = stream.get_final_message()
            else:
                with client.messages.stream(messages=messages, **kwargs) as stream:
                    msg = stream.get_final_message()
        except Exception as e:  # typed errors bubble up with context
            db.log("error", "llm", f"{purpose}: API error {type(e).__name__}: {e}")
            raise
        usd = costs.llm_cost(model, msg.usage)
        total_usd += usd
        costs.record("anthropic", f"{purpose}:{model}", usd, msg.usage.output_tokens, video_id)

        if msg.stop_reason == "pause_turn":
            messages = messages + [{"role": "assistant", "content": msg.content}]
            continue
        if msg.stop_reason == "refusal":
            cat = getattr(getattr(msg, "stop_details", None), "category", None)
            raise LLMError(f"{purpose}: model declined (category={cat})")
        if msg.stop_reason == "max_tokens":
            raise LLMError(f"{purpose}: output truncated at max_tokens={max_tokens}")
        texts = [b.text for b in msg.content if getattr(b, "type", "") == "text"]
        if not texts:
            raise LLMError(f"{purpose}: no text block in response")
        try:
            data = json.loads(texts[-1])
        except json.JSONDecodeError as e:
            raise LLMError(f"{purpose}: invalid JSON: {e}") from e
        db.log("info", "llm", f"{purpose}: ok (${total_usd:.3f})")
        return data
    raise LLMError(f"{purpose}: too many pause_turn continuations")
