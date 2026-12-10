"""team_news, private: News Scorer questions for a News Dossier, and the answers -> schema Factors + capped Nudge."""

from dataclasses import dataclass
from math import prod
from typing import Any

from predict._team_news_research import MatchDossier, NewsDossier, NewsFactor
from predict._team_news_scorers import Answers, NoulQuestion, Question, ScoreQuestion, ScoringFailed
from predict.find import COMPETITIONS, Match
from predict.goals import Nudge
from predict.schema import Factor, LevelProbabilities, NewsScores, ScoreLevel, Side

# The News Scorer rates every News Factor on these 4 levels, once for attack and once for defence.
LEVELS = (
    "No real change: a fringe or backup player (for example the backup goalkeeper or an unused substitute), or an"
    " absence that has already lasted most of the team's last 6 matches",
    "Small change: a rotation player, or a starter with a like-for-like replacement (for example one of several"
    " similar central midfielders)",
    "Clear change: a regular starter whose replacement is noticeably weaker (for example the first-choice"
    " centre-back replaced by a youth player)",
    "Major change: the team's key player in this area with no comparable replacement (for example the top scorer"
    " or main creator for chances created, the first-choice goalkeeper or defensive leader for chances conceded)",
)
LEVEL_NAMES: tuple[ScoreLevel, ...] = ("no", "small", "clear", "major")

# Multipliers per level (v1 tables, unchanged). Attack: on the team's own goals. Concede: on the opponent's goals.
ATTACK_WEAKEN = (1.00, 0.97, 0.92, 0.85)
ATTACK_BOOST = (1.00, 1.03, 1.06, 1.10)
CONCEDE_WEAKEN = (1.00, 1.03, 1.08, 1.15)
CONCEDE_BOOST = (1.00, 0.97, 0.94, 0.90)
NEWS_CAP = (0.75, 1.25)
BOOSTS = frozenset({"return", "hot_streak"})
_NEGLIGIBLE = 0.005  # a multiplier closer to 1 than this has no display effect


@dataclass(frozen=True)
class Asked:
    side: Side
    index: int
    factor: NewsFactor
    p_start: float | None  # from the confirmed XI; None when a start question is asked or none applies

    @property
    def name(self) -> str:
        return f"{self.side}{self.index}"


def questions(match: Match, dossier: MatchDossier) -> tuple[Any, dict[str, Question], list[Asked]]:
    """The scorer's state, every question for one request, and the factors asked about. An absence or doubt for a
    player who does not miss the Match is not asked about. Confirmed lineups replace the start question."""
    teams: tuple[tuple[Side, str, NewsDossier], ...] = (
        ("home", match.home.name, dossier.home),
        ("away", match.away.name, dossier.away),
    )
    asked_questions: dict[str, Question] = {}
    asked: list[Asked] = []
    for side, team, news in teams:
        for i, factor in enumerate(news.factors):
            if factor.misses_match == "no" and factor.kind in ("absence", "doubtful"):
                continue
            p_start = None
            if news.lineup_confirmed and factor.player is not None and factor.in_starting_xi is not None:
                p_start = 1.0 if factor.in_starting_xi else 0.0
            item = Asked(side=side, index=i, factor=factor, p_start=p_start)
            asked.append(item)
            for change, what in (("attack", "creates"), ("defence", "concedes")):
                asked_questions[f"{item.name}_{change}"] = ScoreQuestion(
                    f"How much does this news change how many chances {team} {what} in this Match?"
                    f" News: {factor.summary}",
                    LEVELS,
                )
            if (
                not news.lineup_confirmed
                and factor.player is not None
                and (factor.kind == "doubtful" or factor.misses_match == "likely")
            ):
                asked_questions[f"{item.name}_starts"] = NoulQuestion(
                    f"Will {factor.player} start this Match for {team}?"
                )
    state = {
        "match": {
            "home": match.home.name,
            "away": match.away.name,
            "competition": COMPETITIONS.get(match.competition, (None, match.competition))[1],
            "kickoff": match.kickoff.isoformat(),
            "today": dossier.created_at.date().isoformat(),
        },
        "team_news": {"home": _state(dossier.home, match.home.name), "away": _state(dossier.away, match.away.name)},
    }
    return state, asked_questions, asked


def _state(news: NewsDossier, team: str) -> dict:
    return {
        "team": team,
        "lineup_confirmed": news.lineup_confirmed,
        "factors": [
            f.model_dump(mode="json", include={"kind", "player", "summary", "misses_match", "matches_missed_of_last_6"})
            for f in news.factors
        ],
    }


def score(dossier: MatchDossier, asked: list[Asked], answers: Answers | None) -> tuple[list[Factor], Nudge]:
    """Every dossier factor as a schema Factor (with the scorer's levels where it answered), and the capped Nudge.
    `answers` None (no scorer answered, or nothing to ask) gives unscored factors and no nudge. Raises
    ScoringFailed when `answers` lacks a question that was asked."""
    by_key = {(a.side, a.index): a for a in asked}
    factors: list[Factor] = []
    attack_mults: dict[Side, list[float]] = {"home": [], "away": []}
    concede_mults: dict[Side, list[float]] = {"home": [], "away": []}
    sides: tuple[tuple[Side, NewsDossier], ...] = (("home", dossier.home), ("away", dossier.away))
    for side, news in sides:
        for i, factor in enumerate(news.factors):
            item = by_key.get((side, i))
            if item is None or answers is None:
                factors.append(_factor(side, factor, None, None, None, None, None))
                continue
            attack_p = _levels(answers, f"{item.name}_attack")
            defence_p = _levels(answers, f"{item.name}_defence")
            p_start = item.p_start if item.p_start is not None else answers.nouls.get(f"{item.name}_starts")
            boost = factor.kind in BOOSTS
            attack = _expected(ATTACK_BOOST if boost else ATTACK_WEAKEN, attack_p)
            concede = _expected(CONCEDE_BOOST if boost else CONCEDE_WEAKEN, defence_p)
            if p_start is not None:
                # Weakening news bites when the player is out; a return or streak only helps if the player plays.
                p_scale = 1 - p_start if boost else p_start
                attack, concede = scale_by_start(attack, p_scale), scale_by_start(concede, p_scale)
            attack_mults[side].append(attack)
            concede_mults[side].append(concede)
            factors.append(_factor(side, factor, attack_p, defence_p, p_start, attack, concede))
    low, high = NEWS_CAP

    def multiplier(attacking: Side, defending: Side) -> float:
        return min(max(prod(attack_mults[attacking]) * prod(concede_mults[defending]), low), high)

    return factors, Nudge(home=multiplier("home", "away"), away=multiplier("away", "home"))


def _levels(answers: Answers, name: str) -> tuple[float, ...]:
    probabilities = answers.scores.get(name)
    if probabilities is None:
        raise ScoringFailed(f"{answers.model} gave no answer for {name}")
    if len(probabilities) != len(LEVELS):
        raise ScoringFailed(f"{answers.model} answered {name} with {len(probabilities)} levels, expected {len(LEVELS)}")
    return probabilities


def _expected(table: tuple[float, ...], probabilities: tuple[float, ...]) -> float:
    """multiplier = Σ P(level) × table value."""
    return sum(p * m for p, m in zip(probabilities, table, strict=True))


def scale_by_start(m: float, p_scale: float) -> float:
    """A multiplier softened by the chance it applies: 1 − (1 − m)(1 − p_scale)."""
    return 1 - (1 - m) * (1 - p_scale)


def _factor(
    side: Side,
    factor: NewsFactor,
    attack_p: tuple[float, ...] | None,
    defence_p: tuple[float, ...] | None,
    p_start: float | None,
    attack: float | None,
    concede: float | None,
) -> Factor:
    """Display fields: `affects` is the area the factor moves most; `direction` is whether it makes the team
    better (up) or worse (down) there; `level` is the scorer's most likely level for that area."""
    scores = affects = level = None
    direction = "none"
    if attack_p is not None and defence_p is not None and attack is not None and concede is not None:
        scores = NewsScores(attack=_level_probabilities(attack_p), defence=_level_probabilities(defence_p))
        attack_effect, defence_effect = abs(attack - 1), abs(concede - 1)
        area = "attack" if attack_effect >= defence_effect else "defence"
        probabilities = attack_p if area == "attack" else defence_p
        level = LEVEL_NAMES[max(range(len(probabilities)), key=probabilities.__getitem__)]
        if max(attack_effect, defence_effect) >= _NEGLIGIBLE:
            affects = area
            direction = "up" if factor.kind in BOOSTS else "down"
    return Factor(
        team=side,
        kind=factor.kind,
        player=factor.player,
        summary=factor.summary,
        misses_match=factor.misses_match,
        matches_missed_of_last_6=factor.matches_missed_of_last_6,
        sources=list(factor.sources),
        scores=scores,
        p_start=p_start,
        affects=affects,
        direction=direction,
        level=level,
    )


def _level_probabilities(probabilities: tuple[float, ...]) -> LevelProbabilities:
    return LevelProbabilities(
        **{name: min(max(p, 0.0), 1.0) for name, p in zip(LEVEL_NAMES, probabilities, strict=True)}
    )
