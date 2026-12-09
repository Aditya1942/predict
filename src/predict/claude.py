"""The one Claude Agent SDK runner (the only `asyncio.run`), plus its fake. Seam: `ClaudeRunner`.

Used by the find fallback, team_news and conclusion. Subscription login only: never `ANTHROPIC_API_KEY`.
"""

import asyncio
import json
import os
from collections.abc import Callable, Sequence
from contextlib import aclosing
from dataclasses import dataclass, field
from typing import Any, Protocol

MAX_TURNS = 30


class ClaudeFailed(Exception):
    """A Claude run failed; the message is fit to show the user (callers turn it into a Warning or Stop)."""


@dataclass(frozen=True)
class ClaudeResult:
    text: str  # the final answer text
    structured: Any | None = None  # parsed JSON when `output_schema` was given


class ClaudeRunner(Protocol):
    model: str

    def run(
        self,
        prompt: str,
        *,
        tools: Sequence[str] = (),
        output_schema: dict | None = None,
        mcp_servers: dict[str, dict] | None = None,
        max_turns: int = MAX_TURNS,
    ) -> ClaudeResult:
        """One agent run. `tools` are the only tools allowed (e.g. "WebSearch", "WebFetch", "mcp__obscura__...").
        `output_schema` is a JSON schema (refs are inlined here); the parsed object comes back as `structured`.
        Raises ClaudeFailed."""
        ...


class SdkClaude:
    """ClaudeRunner over claude-agent-sdk, with none of the user's or project's Claude settings."""

    def __init__(self, model: str, *, progress: Callable[[str], None] = lambda message: None) -> None:
        self.model = model
        self._progress = progress

    def run(
        self,
        prompt: str,
        *,
        tools: Sequence[str] = (),
        output_schema: dict | None = None,
        mcp_servers: dict[str, dict] | None = None,
        max_turns: int = MAX_TURNS,
    ) -> ClaudeResult:
        from claude_agent_sdk import ClaudeAgentOptions

        env = {"ANTHROPIC_API_KEY": ""} if os.environ.get("ANTHROPIC_API_KEY") else {}  # subscription login only
        options = ClaudeAgentOptions(
            model=self.model,
            tools=list(tools),
            allowed_tools=list(tools),
            setting_sources=[],
            max_turns=max_turns,
            mcp_servers=mcp_servers or {},
            env=env,
            output_format=None
            if output_schema is None
            else {"type": "json_schema", "schema": inline_refs(output_schema)},
        )
        try:
            result = asyncio.run(_final_result(prompt, options))
        except Exception as exc:  # the SDK raises its own errors, plus whatever the CLI subprocess throws
            raise ClaudeFailed(f"Claude run failed: {exc}") from exc
        return _parse(result, structured=output_schema is not None)


async def _final_result(prompt: str, options: Any) -> Any:
    from claude_agent_sdk import ResultMessage, query

    last = None
    async with aclosing(query(prompt=prompt, options=options)) as messages:
        async for message in messages:
            if isinstance(message, ResultMessage):
                last = message
    return last


def _parse(result: Any, *, structured: bool) -> ClaudeResult:
    if result is None:
        raise ClaudeFailed("Claude run failed: no result message came back")
    if result.is_error:
        detail = "; ".join(getattr(result, "errors", None) or []) or result.result or ""
        raise ClaudeFailed(f"Claude run failed: {result.subtype}" + (f": {detail}" if detail else ""))
    if not structured:
        return ClaudeResult(text=result.result or "")
    raw = result.structured_output
    if raw is None:
        raise ClaudeFailed("Claude run failed: no structured output came back")
    try:
        parsed = json.loads(raw) if isinstance(raw, str) else raw
    except ValueError as exc:
        raise ClaudeFailed("Claude run failed: structured output was not JSON") from exc
    return ClaudeResult(text=result.result or "", structured=parsed)


def inline_refs(schema: dict) -> dict:
    """A copy of a JSON schema with every `$ref` replaced by the definition it points at, and `$defs` removed."""
    defs = schema.get("$defs", {})

    def resolve(node: Any, active: frozenset[str]) -> Any:
        if isinstance(node, list):
            return [resolve(item, active) for item in node]
        if not isinstance(node, dict):
            return node
        resolved = {key: resolve(value, active) for key, value in node.items() if key not in ("$ref", "$defs")}
        ref = node.get("$ref")
        if ref is None:
            return resolved
        name = ref.removeprefix("#/$defs/")
        if name not in defs or name in active:
            raise ValueError(f"cannot inline {ref!r}: " + ("it is recursive" if name in defs else "no such definition"))
        return {**resolve(defs[name], active | {name}), **resolved}

    return resolve(schema, frozenset())


@dataclass
class FakeClaude:
    """ClaudeRunner for tests: answers from `responses` in order (a ClaudeResult, or an exception to raise),
    and records each call's prompt and options in `calls`."""

    responses: list[ClaudeResult | Exception] = field(default_factory=list)
    model: str = "fake-claude"
    calls: list[dict] = field(default_factory=list)

    def run(
        self,
        prompt: str,
        *,
        tools: Sequence[str] = (),
        output_schema: dict | None = None,
        mcp_servers: dict[str, dict] | None = None,
        max_turns: int = MAX_TURNS,
    ) -> ClaudeResult:
        self.calls.append(
            {"prompt": prompt, "tools": list(tools), "output_schema": output_schema, "mcp_servers": mcp_servers}
        )
        if not self.responses:
            raise ClaudeFailed("FakeClaude: no response queued")
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response
