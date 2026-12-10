"""The Prediction document, schema v2 (spec §11; v2 adds `scorelines`).

One JSON document is the CLI's `--json` output, the Prediction History body and the future API response.
The pipeline builds these models, history stores `model_dump_json()`, and render parses it back through them.
Every field is always written; "absent" values are `null`, never missing keys.

Versions: v1 documents (stored before Scoreline Probabilities existed) still parse, with `scorelines` = null;
readers fill it in on read (`goals.with_scorelines`). New documents are v2 and always carry `scorelines`.
Documents stored before the News Scorer rename (`kev`, `kev_model`) still parse into `scores`, `scorer_model`.
"""

from datetime import date
from typing import Annotated, Any, Literal

from pydantic import AliasChoices, AwareDatetime, BaseModel, ConfigDict, Field

Side = Literal["home", "away"]
Probability = Annotated[float, Field(ge=0.0, le=1.0)]
ScoreLevel = Literal["no", "small", "clear", "major"]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, validate_by_name=True, validate_by_alias=True)


# --- match ---


class Score(_Model):
    home: int = Field(ge=0)
    away: int = Field(ge=0)


class SourceIds(_Model):
    football_data_org: int | None
    api_football: int | None


class Match(_Model):
    competition: str
    competition_name: str
    home: str  # canonical football-data.org name
    away: str
    kickoff: AwareDatetime
    status: Literal["scheduled", "in_play"]  # a finished Match is refused, never predicted
    score: Score | None  # set while in play
    minute: int | None
    source_ids: SourceIds


# --- markets ---


class ResultProbabilities(_Model):
    home: Probability
    draw: Probability
    away: Probability


class OverUnderProbabilities(_Model):
    over: Probability
    under: Probability


class MatchResultMarket(_Model):
    market: Literal["match_result"]
    probabilities: ResultProbabilities
    pick: Literal["home", "draw", "away"]


class TotalGoalsMarket(_Model):
    market: Literal["total_goals"]
    line: float
    probabilities: OverUnderProbabilities
    pick: Literal["over", "under"]


Market = Annotated[MatchResultMarket | TotalGoalsMarket, Field(discriminator="market")]


# --- projected goals ---


class SidePair(_Model):
    home: float
    away: float


class ProjectedGoals(_Model):
    stats: SidePair
    final: SidePair
    team_news_multiplier: SidePair


# --- second opinion ---


class SecondOpinionMatchResult(_Model):
    market: Literal["match_result"]
    probabilities: ResultProbabilities


class SecondOpinionTotalGoals(_Model):
    """API-Football gives no Total Goals %, only an over/under pick when it names or implies this Line."""

    market: Literal["total_goals"]
    line: float
    probabilities: None
    pick: Literal["over", "under"] | None


SecondOpinionMarket = Annotated[SecondOpinionMatchResult | SecondOpinionTotalGoals, Field(discriminator="market")]


class SecondOpinion(_Model):
    source: Literal["api_football"]
    status: Literal["ok", "skipped"]  # skipped: the reason is in `warnings`
    markets: list[SecondOpinionMarket]
    advice: str | None
    raw: dict[str, Any] | None


# --- team news ---


class Lineups(_Model):
    status: Literal["not_out", "confirmed"]
    expected_at: AwareDatetime | None


class LevelProbabilities(_Model):
    no: Probability
    small: Probability
    clear: Probability
    major: Probability


class NewsScores(_Model):
    attack: LevelProbabilities  # "chances created"
    defence: LevelProbabilities  # "chances conceded"


class Factor(_Model):
    """One News Factor from the dossier, plus what the News Scorer made of it."""

    team: Side
    kind: Literal["absence", "doubtful", "return", "rotation", "hot_streak", "cold_streak"]
    player: str | None
    summary: str
    misses_match: Literal["yes", "likely", "no", "n/a"]
    matches_missed_of_last_6: int | None
    sources: list[str]
    scores: NewsScores | None = Field(validation_alias=AliasChoices("scores", "kev"))  # None: not scored
    p_start: Probability | None
    # display fields
    affects: Literal["attack", "defence"] | None
    direction: Literal["up", "down", "none"]
    level: ScoreLevel | None  # the scorer's most likely level


class TeamNews(_Model):
    lineups: Lineups
    factors: list[Factor]


# --- key stats, warnings, versions ---


class KeyStats(_Model):
    attack: float
    defence: float
    xg_for_last6: float | None
    xg_against_last6: float | None
    league_strength: float | None  # Champions League Matches only


class SideKeyStats(_Model):
    home: KeyStats
    away: KeyStats


class Warning(_Model):  # spec name; shadows the builtin only inside this module
    source: str
    message: str


class Versions(_Model):
    app: str
    claude_model: str | None
    scorer_model: str | None = Field(validation_alias=AliasChoices("scorer_model", "kev_model"))
    xi: float
    window_seasons: int
    data_as_of: dict[str, date]  # per league code, and "uefa"


# --- scoreline probabilities ---

SCORELINE_CAP = 5  # grid rows/columns 0..5, then one "6+" tail bucket


class Scorelines(_Model):
    """Scoreline Probabilities: P(final score). `grid[h][a]` for h, a in 0..5; index 6 is the "6+" tail on that
    side. Sums to 1. From the same Dixon-Coles grid as the Markets (`goals.score_grid`, final Projected Goals)."""

    rho: float  # the Dixon-Coles ρ used
    grid: list[list[Probability]]


# --- document ---


class Prediction(_Model):
    schema_version: Literal[1, 2]
    id: int | None  # assigned by the Prediction History on save
    made_at: AwareDatetime
    match: Match
    markets: list[Market]
    projected_goals: ProjectedGoals
    second_opinion: SecondOpinion
    team_news: TeamNews
    key_stats: SideKeyStats
    conclusion: str | None
    warnings: list[Warning]
    versions: Versions
    scorelines: Scorelines | None = None  # v2; None only in v1 documents
