"""team_news: Match -> Team News + nudge (spec §8). Hides the Claude research prompt (+ optional Obscura MCP),
the Kev client + questions, the nudge tables, and the dossier / Kev-score caches. Never stops a Prediction.

Flow: Claude researches one News Dossier per team -> one Kev request scores every factor -> multipliers ->
capped Nudge. Caches (under `cache_dir/team_news/`): the dossier for 6 h, ignored once kickoff is <= 75 min away
without confirmed lineups; Kev answers keyed by a hash of the request (dossier + questions). `fresh=True` skips
reading both, and still writes.
"""

import hashlib
import json
import os
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from pydantic import ValidationError

from predict._team_news_kev import (
    FakeKev,
    HttpKev,
    KevAnswers,
    KevClient,
    KevFailed,
    KevQuestion,
    NoulQuestion,
    ScoreQuestion,
)
from predict._team_news_research import MatchDossier, research
from predict._team_news_scoring import questions, score
from predict.claude import ClaudeFailed, ClaudeRunner
from predict.find import Match
from predict.goals import Nudge
from predict.schema import Lineups, TeamNews, Warning

__all__ = [
    "FakeKev",
    "HttpKev",
    "KevAnswers",
    "KevClient",
    "KevFailed",
    "KevQuestion",
    "NoulQuestion",
    "ScoreQuestion",
    "TeamNewsResult",
    "team_news",
]

DOSSIER_TTL = timedelta(hours=6)
LINEUP_WINDOW = timedelta(minutes=75)  # a dossier without confirmed lineups is not reused this close to kickoff
LINEUPS_EXPECTED_BEFORE_KICKOFF = timedelta(hours=1)
SOURCE = "team_news"


@dataclass(frozen=True)
class TeamNewsResult:
    news: TeamNews
    nudge: Nudge
    kev_model: str | None  # None when Kev was not used
    warnings: tuple[Warning, ...] = ()


def team_news(
    match: Match,
    now: datetime,
    *,
    claude: ClaudeRunner,
    kev: KevClient,
    cache_dir: Path,
    fresh: bool,
    obscura_path: str,
) -> TeamNewsResult:
    """Never raises for a source failure: Claude failing gives empty news and no nudge; Kev failing gives the
    dossier unscored and no nudge; each with a Warning."""
    cache = _Cache(cache_dir / "team_news")
    warnings: list[Warning] = []

    dossier_key = _hash([match.competition, match.home.name, match.away.name, match.kickoff.isoformat(), claude.model])
    dossier = None if fresh else cache.read_dossier(dossier_key)
    if dossier is not None and not _reusable(dossier, match, now):
        dossier = None
    if dossier is None:
        try:
            dossier, notes = research(match, now, claude, obscura_path)
        except ClaudeFailed as exc:
            warnings.append(Warning(source=SOURCE, message=f"{exc}; Projected Goals are stats-only"))
            return TeamNewsResult(_news(match, None, []), Nudge(), None, tuple(warnings))
        warnings += notes
        cache.write(f"dossier-{dossier_key}", dossier.model_dump(mode="json"))

    state, asked_questions, asked = questions(match, dossier)
    answers: KevAnswers | None = None
    kev_key = _hash({"state": state, "questions": {n: _plain(q) for n, q in asked_questions.items()}})
    if asked_questions and not fresh:
        answers = cache.read_answers(kev_key)
    fetched = False
    if asked_questions and answers is None:
        try:
            answers, fetched = kev.ask(state, asked_questions), True
        except KevFailed as exc:
            warnings.append(_kev_warning(exc))
    try:
        factors, nudge = score(dossier, asked, answers)
    except KevFailed as exc:
        warnings.append(_kev_warning(exc))
        answers, fetched = None, False
        factors, nudge = score(dossier, asked, None)
    if answers is not None and fetched:
        cache.write(f"kev-{kev_key}", {"model": answers.model, "scores": answers.scores, "nouls": answers.nouls})
    return TeamNewsResult(_news(match, dossier, factors), nudge, answers.model if answers else None, tuple(warnings))


def _kev_warning(exc: KevFailed) -> Warning:
    return Warning(source="kev", message=f"{exc}; Team News is shown without a nudge")


def _reusable(dossier: MatchDossier, match: Match, now: datetime) -> bool:
    if now - dossier.created_at >= DOSSIER_TTL:
        return False
    return dossier.lineups_confirmed or match.kickoff - now > LINEUP_WINDOW


def _news(match: Match, dossier: MatchDossier | None, factors: list) -> TeamNews:
    confirmed = dossier is not None and dossier.lineups_confirmed
    lineups = Lineups(
        status="confirmed" if confirmed else "not_out",
        expected_at=None if confirmed else match.kickoff - LINEUPS_EXPECTED_BEFORE_KICKOFF,
    )
    return TeamNews(lineups=lineups, factors=factors)


def _plain(question: KevQuestion) -> dict:
    if isinstance(question, ScoreQuestion):
        return {"score": question.instructions, "levels": list(question.levels)}
    return {"noul": question.instructions}


def _hash(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:32]


class _Cache:
    """JSON files under one directory. Unreadable or malformed entries count as missing."""

    def __init__(self, root: Path) -> None:
        self._root = root

    def read_dossier(self, key: str) -> MatchDossier | None:
        data = self._read(f"dossier-{key}")
        try:
            return None if data is None else MatchDossier.model_validate(data)
        except ValidationError:
            return None

    def read_answers(self, key: str) -> KevAnswers | None:
        data = self._read(f"kev-{key}")
        try:
            return KevAnswers(
                model=str(data["model"]),
                scores={name: tuple(float(p) for p in ps) for name, ps in data["scores"].items()},
                nouls={name: float(p) for name, p in data["nouls"].items()},
            )
        except (TypeError, KeyError, ValueError):
            return None

    def write(self, name: str, data: object) -> None:
        try:
            self._root.mkdir(parents=True, exist_ok=True)
            path = self._root / f"{name}.json"
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1))
            os.replace(tmp, path)
        except OSError:
            pass  # a cache that cannot be written only costs a re-run

    def _read(self, name: str) -> object | None:
        try:
            return json.loads((self._root / f"{name}.json").read_text())
        except (OSError, ValueError):
            return None
