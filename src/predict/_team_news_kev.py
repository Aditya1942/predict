"""team_news, private: the Kev seam. `KevClient` (Protocol), `HttpKev` (one POST to Kev's System One endpoint,
`scripts/kev-serve.sh`) and `FakeKev`. Re-exported from `predict.team_news`.

Wire format (captured in tests/fixtures/kev/): POST {base_url}/v1/systemone
  request  {"state": <any JSON>, "model": "kev-latest",
            "questions": {name: {"type": "score", "instructions": str, "criteria": [level, ...]}
                               | {"type": "noul", "instructions": str}}}
  response {"model": str, "answers": {name: {"type": "score", "probabilities": {"0": p, ...}, ...}
                                           | {"type": "noul", "noul": p}}, "usage": {...}, "latency_ms": float}
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx

KEV_MODEL = "kev-latest"
TIMEOUT = 120.0  # seconds; a 4B model scoring ~25 questions on a laptop


class KevFailed(Exception):
    """Kev could not answer; the message is fit to show the user."""


@dataclass(frozen=True)
class ScoreQuestion:
    instructions: str
    levels: tuple[str, ...]  # in order, level 0 first


@dataclass(frozen=True)
class NoulQuestion:
    """A yes/no question; Kev answers with the probability of yes."""

    instructions: str


KevQuestion = ScoreQuestion | NoulQuestion


@dataclass(frozen=True)
class KevAnswers:
    model: str
    scores: dict[str, tuple[float, ...]]  # one probability per level, in level order, summing to 1
    nouls: dict[str, float]  # probability of yes


class KevClient(Protocol):
    def ask(self, state: Any, questions: Mapping[str, KevQuestion]) -> KevAnswers:
        """Every question answered in one request, against one `state`. Raises KevFailed."""
        ...


class HttpKev:
    """KevClient over a local Kev server (System One API)."""

    def __init__(self, base_url: str, client: httpx.Client, *, timeout: float = TIMEOUT) -> None:
        self._url = base_url.rstrip("/")
        self._client = client
        self._timeout = timeout

    def ask(self, state: Any, questions: Mapping[str, KevQuestion]) -> KevAnswers:
        body = {"state": state, "model": KEV_MODEL, "questions": {name: _wire(q) for name, q in questions.items()}}
        try:
            response = self._client.post(f"{self._url}/v1/systemone", json=body, timeout=self._timeout)
        except httpx.ConnectError as exc:
            raise KevFailed(f"Kev is not running at {self._url}; start it with scripts/kev-serve.sh") from exc
        except httpx.HTTPError as exc:
            raise KevFailed(f"Kev request failed: {type(exc).__name__}: {exc}") from exc
        if response.status_code != 200:
            raise KevFailed(f"Kev request failed: HTTP {response.status_code}: {response.text[:200]}")
        try:
            data = response.json()
            answers = data["answers"]
            return KevAnswers(
                model=str(data.get("model") or KEV_MODEL),
                scores={
                    name: _by_level(name, _answer(answers, name, "score")["probabilities"], len(q.levels))
                    for name, q in questions.items()
                    if isinstance(q, ScoreQuestion)
                },
                nouls={
                    name: min(max(float(_answer(answers, name, "noul")["noul"]), 0.0), 1.0)
                    for name, q in questions.items()
                    if isinstance(q, NoulQuestion)
                },
            )
        except (ValueError, KeyError, TypeError) as exc:
            raise KevFailed(f"Kev gave an answer that could not be read: {exc}") from exc


def _wire(question: KevQuestion) -> dict:
    if isinstance(question, ScoreQuestion):
        return {"type": "score", "instructions": question.instructions, "criteria": list(question.levels)}
    return {"type": "noul", "instructions": question.instructions}


def _answer(answers: dict, name: str, kind: str) -> dict:
    answer = answers.get(name)
    if not isinstance(answer, dict) or answer.get("type") != kind:
        raise KevFailed(f"Kev gave no {kind} answer for {name}")
    return answer


def _by_level(name: str, probabilities: dict, count: int) -> tuple[float, ...]:
    """Probabilities keyed by level number ("0", "1", ...) as a tuple in level order; a level left out is 0; the
    result is renormalised to sum to 1."""
    by_level = {int(level): float(p) for level, p in probabilities.items()}
    if not set(by_level) <= set(range(count)):
        raise KevFailed(f"Kev scored {name} on levels {sorted(by_level)}, but {count} were asked")
    ordered = [max(by_level.get(level, 0.0), 0.0) for level in range(count)]
    total = sum(ordered)
    if total <= 0:
        raise KevFailed(f"Kev gave {name} no probability on any level")
    return tuple(p / total for p in ordered)


@dataclass
class FakeKev:
    """KevClient for tests. Every Score question gets `score` (or `overrides[name]`), every Noul gets `noul` (or
    `overrides[name]`); `error` is raised instead when set. Each call's state and questions land in `calls`."""

    score: tuple[float, ...] = (1.0, 0.0, 0.0, 0.0)
    noul: float = 1.0
    overrides: dict[str, tuple[float, ...] | float] = field(default_factory=dict)
    error: Exception | None = None
    model: str = "fake-kev"
    calls: list[dict] = field(default_factory=list)

    def ask(self, state: Any, questions: Mapping[str, KevQuestion]) -> KevAnswers:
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
        return KevAnswers(model=self.model, scores=scores, nouls=nouls)
