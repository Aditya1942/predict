"""team_news, private: the News Scorer seam. `NewsScorer` (Protocol), `HttpKev` (one POST to Kev's System One
endpoint, `scripts/kev-serve.sh`), `ClaudeScorer` (one Claude run with structured output, used when Kev can't
answer) and `FakeScorer`. Re-exported from `predict.team_news`.

Kev wire format (captured in tests/fixtures/kev/): POST {base_url}/v1/systemone
  request  {"state": <any JSON>, "model": "kev-latest",
            "questions": {name: {"type": "score", "instructions": str, "criteria": [level, ...]}
                               | {"type": "noul", "instructions": str}}}
  response {"model": str, "answers": {name: {"type": "score", "probabilities": {"0": p, ...}, ...}
                                           | {"type": "noul", "noul": p}}, "usage": {...}, "latency_ms": float}
"""

import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx

from predict.claude import ClaudeFailed, ClaudeRunner

KEV_MODEL = "kev-latest"
TIMEOUT = 120.0  # seconds; a 4B model scoring ~25 questions on a laptop
CLAUDE_MAX_TURNS = 5


class ScoringFailed(Exception):
    """A News Scorer could not answer; the message is fit to show the user."""


@dataclass(frozen=True)
class ScoreQuestion:
    instructions: str
    levels: tuple[str, ...]  # in order, level 0 first


@dataclass(frozen=True)
class NoulQuestion:
    """A yes/no question; the scorer answers with the probability of yes."""

    instructions: str


Question = ScoreQuestion | NoulQuestion


@dataclass(frozen=True)
class Answers:
    model: str
    scores: dict[str, tuple[float, ...]]  # one probability per level, in level order, summing to 1
    nouls: dict[str, float]  # probability of yes


class NewsScorer(Protocol):
    name: str  # shown to the user, e.g. "Kev"
    model: str  # identifies the scorer in the score cache key

    def ask(self, state: Any, questions: Mapping[str, Question]) -> Answers:
        """Every question answered in one request, against one `state`. Raises ScoringFailed."""
        ...


class HttpKev:
    """NewsScorer over a local Kev server (System One API)."""

    name = "Kev"
    model = KEV_MODEL

    def __init__(self, base_url: str, client: httpx.Client, *, timeout: float = TIMEOUT) -> None:
        self._url = base_url.rstrip("/")
        self._client = client
        self._timeout = timeout

    def ask(self, state: Any, questions: Mapping[str, Question]) -> Answers:
        body = {"state": state, "model": KEV_MODEL, "questions": {name: _wire(q) for name, q in questions.items()}}
        try:
            response = self._client.post(f"{self._url}/v1/systemone", json=body, timeout=self._timeout)
        except httpx.ConnectError as exc:
            raise ScoringFailed(f"Kev is not running at {self._url}; start it with scripts/kev-serve.sh") from exc
        except httpx.HTTPError as exc:
            raise ScoringFailed(f"Kev request failed: {type(exc).__name__}: {exc}") from exc
        if response.status_code != 200:
            raise ScoringFailed(f"Kev request failed: HTTP {response.status_code}: {response.text[:200]}")
        try:
            data = response.json()
            answers = data["answers"]
            return Answers(
                model=str(data.get("model") or KEV_MODEL),
                scores={
                    name: _by_level("Kev", name, _answer(answers, name, "score")["probabilities"], len(q.levels))
                    for name, q in questions.items()
                    if isinstance(q, ScoreQuestion)
                },
                nouls={
                    name: _clamp(_answer(answers, name, "noul")["noul"])
                    for name, q in questions.items()
                    if isinstance(q, NoulQuestion)
                },
            )
        except (ValueError, KeyError, TypeError) as exc:
            raise ScoringFailed(f"Kev gave an answer that could not be read: {exc}") from exc


def _wire(question: Question) -> dict:
    if isinstance(question, ScoreQuestion):
        return {"type": "score", "instructions": question.instructions, "criteria": list(question.levels)}
    return {"type": "noul", "instructions": question.instructions}


def _answer(answers: dict, name: str, kind: str) -> dict:
    answer = answers.get(name)
    if not isinstance(answer, dict) or answer.get("type") != kind:
        raise ScoringFailed(f"Kev gave no {kind} answer for {name}")
    return answer


CLAUDE_PROMPT = """\
You are scoring football Team News for one Match. The Match and each team's News Factors are in this JSON:

{state}

Answer every question below about this Match.
- A "score" question lists levels in order (level 0 first). Give a probability for each level, in that order,
  that together add up to 1. Spread probability across levels when you are unsure; don't put 1 on one level
  unless the news leaves no doubt.
- A "yes/no" question: give the probability that the answer is yes.

Questions:
{questions}
"""


class ClaudeScorer:
    """NewsScorer over one Claude run with structured output. Its level probabilities are Claude's stated
    judgement, not calibrated likelihoods (ADR 0001): only the capped Nudge depends on them."""

    name = "Claude"

    def __init__(self, claude: ClaudeRunner) -> None:
        self._claude = claude
        self.model = claude.model

    def ask(self, state: Any, questions: Mapping[str, Question]) -> Answers:
        try:
            result = self._claude.run(
                CLAUDE_PROMPT.format(
                    state=json.dumps(state, ensure_ascii=False, indent=1), questions=_describe(questions)
                ),
                output_schema=_schema(questions),
                max_turns=CLAUDE_MAX_TURNS,
            )
        except ClaudeFailed as exc:
            raise ScoringFailed(f"Claude could not score Team News: {exc}") from exc
        data = result.structured
        try:
            return Answers(
                model=self.model,
                scores={
                    name: _by_level("Claude", name, dict(enumerate(data[name])), len(q.levels))
                    for name, q in questions.items()
                    if isinstance(q, ScoreQuestion)
                },
                nouls={name: _clamp(data[name]) for name, q in questions.items() if isinstance(q, NoulQuestion)},
            )
        except (ValueError, KeyError, TypeError) as exc:
            raise ScoringFailed(f"Claude gave a Team News score that could not be read: {exc}") from exc


def _describe(questions: Mapping[str, Question]) -> str:
    lines = []
    for name, q in questions.items():
        if isinstance(q, ScoreQuestion):
            levels = "\n".join(f"    {i}. {level}" for i, level in enumerate(q.levels))
            lines.append(f"- {name} (score): {q.instructions}\n  Levels:\n{levels}")
        else:
            lines.append(f"- {name} (yes/no): {q.instructions}")
    return "\n".join(lines)


def _schema(questions: Mapping[str, Question]) -> dict:
    probability = {"type": "number", "minimum": 0, "maximum": 1}
    properties = {
        name: {"type": "array", "items": probability, "minItems": len(q.levels), "maxItems": len(q.levels)}
        if isinstance(q, ScoreQuestion)
        else probability
        for name, q in questions.items()
    }
    return {"type": "object", "properties": properties, "required": list(questions), "additionalProperties": False}


def _clamp(p: Any) -> float:
    return min(max(float(p), 0.0), 1.0)


def _by_level(scorer: str, name: str, probabilities: Mapping, count: int) -> tuple[float, ...]:
    """Probabilities keyed by level number (0 or "0", ...) as a tuple in level order; a level left out is 0; the
    result is renormalised to sum to 1."""
    by_level = {int(level): float(p) for level, p in probabilities.items()}
    if not set(by_level) <= set(range(count)):
        raise ScoringFailed(f"{scorer} scored {name} on levels {sorted(by_level)}, but {count} were asked")
    ordered = [max(by_level.get(level, 0.0), 0.0) for level in range(count)]
    total = sum(ordered)
    if total <= 0:
        raise ScoringFailed(f"{scorer} gave {name} no probability on any level")
    return tuple(p / total for p in ordered)


@dataclass
class FakeScorer:
    """NewsScorer for tests. Every Score question gets `score` (or `overrides[name]`), every Noul gets `noul` (or
    `overrides[name]`); `error` is raised instead when set. Each call's state and questions land in `calls`."""

    score: tuple[float, ...] = (1.0, 0.0, 0.0, 0.0)
    noul: float = 1.0
    overrides: dict[str, tuple[float, ...] | float] = field(default_factory=dict)
    error: Exception | None = None
    model: str = "fake-kev"
    name: str = "Fake"
    calls: list[dict] = field(default_factory=list)

    def ask(self, state: Any, questions: Mapping[str, Question]) -> Answers:
        self.calls.append({"state": state, "questions": dict(questions)})
        if self.error is not None:
            raise self.error
        scores: dict[str, tuple[float, ...]] = {}
        nouls: dict[str, float] = {}
        for name, question in questions.items():
            answer = self.overrides.get(name)
            if isinstance(question, ScoreQuestion):
                scores[name] = tuple(answer) if isinstance(answer, tuple) else self.score
            else:
                nouls[name] = float(answer) if isinstance(answer, int | float) else self.noul
        return Answers(model=self.model, scores=scores, nouls=nouls)
