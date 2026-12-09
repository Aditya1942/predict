"""team_news, private: the Claude research prompt, its output schema, Obscura, and cleaning the News Dossier."""

import os
import shutil
from datetime import UTC, datetime
from typing import Literal
from urllib.parse import urlsplit

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, ValidationError

from predict.claude import ClaudeFailed, ClaudeRunner
from predict.find import COMPETITIONS, Match
from predict.schema import Warning

MAX_SEARCHES_PER_TEAM = 4
MAX_FACTORS_PER_TEAM = 6
FORBIDDEN_DOMAINS = ("fotmob.com", "sofascore.com")
WEB_TOOLS = ("WebSearch", "WebFetch")
# Read-only Obscura tools (`obscura mcp`): no fill/type/forms/cookies/storage/evaluate/screenshot/pdf.
OBSCURA_TOOLS = tuple(
    f"mcp__obscura__browser_{name}"
    for name in ("navigate", "markdown", "extract", "links", "scroll", "wait_for_text", "click", "back")
)

FactorKind = Literal["absence", "doubtful", "return", "rotation", "hot_streak", "cold_streak"]


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="ignore")


class NewsFactor(_Model):
    """One item of Team News."""

    kind: FactorKind
    player: str | None = Field(default=None, description="The player this is about, if it is about one")
    summary: str = Field(description="One or two plain sentences of fact")
    misses_match: Literal["yes", "likely", "no", "n/a"] = Field(
        description="Whether the player misses this Match, with every date resolved against kickoff; n/a if this is"
        " not a question of availability"
    )
    matches_missed_of_last_6: int | None = Field(
        default=None, description="For an absence: how many of the team's last 6 matches the player missed"
    )
    in_starting_xi: bool | None = Field(
        default=None,
        description="Only once this team's official starting lineup is published and this is about one player:"
        " whether the player is in the starting XI; otherwise null",
    )
    sources: list[str] = Field(default_factory=list, description="URLs the facts come from")


class NewsDossier(_Model):
    """One team's Team News for one Match."""

    lineup_confirmed: bool = Field(default=False, description="True once the official starting XI is published")
    factors: list[NewsFactor] = Field(description="Ranked by importance, most important first; empty if no news")


class ResearchOutput(_Model):
    """What the research run must return: one News Dossier per team."""

    home: NewsDossier
    away: NewsDossier


class MatchDossier(_Model):
    """Both teams' cleaned News Dossiers, with when and by which Claude model they were made (the cached item)."""

    home: NewsDossier
    away: NewsDossier
    created_at: AwareDatetime
    claude_model: str

    @property
    def lineups_confirmed(self) -> bool:
        return self.home.lineup_confirmed and self.away.lineup_confirmed


def obscura_command(obscura_path: str) -> str | None:
    """The Obscura binary: `obscura_path` when set (and executable), else `obscura` on PATH, else None."""
    if obscura_path:
        return obscura_path if os.access(obscura_path, os.X_OK) else None
    return shutil.which("obscura")


def research(
    match: Match, now: datetime, claude: ClaudeRunner, obscura_path: str
) -> tuple[MatchDossier, list[Warning]]:
    """One Claude run for both teams. Raises ClaudeFailed (also when the answer does not fit the schema)."""
    warnings: list[Warning] = []
    command = obscura_command(obscura_path)
    if command is None:
        missing = f"OBSCURA_PATH {obscura_path!r} is not executable" if obscura_path else "obscura is not on PATH"
        warnings.append(Warning(source="team_news", message=f"{missing}; Team News read pages with WebFetch only"))
        tools, servers = list(WEB_TOOLS), None
    else:
        tools = [*WEB_TOOLS, *OBSCURA_TOOLS]
        servers = {"obscura": {"type": "stdio", "command": command, "args": ["mcp"]}}
    result = claude.run(
        build_prompt(match, now, obscura=command is not None),
        tools=tools,
        output_schema=ResearchOutput.model_json_schema(),
        mcp_servers=servers,
    )
    try:
        output = ResearchOutput.model_validate(result.structured)
    except ValidationError as exc:
        raise ClaudeFailed(
            f"Claude research failed: the answer did not fit the schema ({exc.error_count()} errors)"
        ) from exc
    dossier = MatchDossier(home=clean(output.home), away=clean(output.away), created_at=now, claude_model=claude.model)
    return dossier, warnings


def build_prompt(match: Match, now: datetime, *, obscura: bool) -> str:
    kickoff = match.kickoff.astimezone(UTC)
    competition = COMPETITIONS.get(match.competition, (None, match.competition))[1]
    reading = (
        [
            "- Find pages with WebSearch. Read them with the Obscura browser tools (mcp__obscura__browser_navigate,"
            " then browser_markdown or browser_extract), which also render JavaScript pages. Use browser_click only"
            " to dismiss a cookie or consent banner; never fill in forms or log in. Fall back to WebFetch when"
            " Obscura cannot read a page.",
        ]
        if obscura
        else ["- Find pages with WebSearch and read them with WebFetch."]
    )
    lines = [
        "You are researching Team News for one football Match. The result feeds a probability model, so accuracy"
        " matters more than volume.",
        "",
        f"Match: {match.home.name} (home) v {match.away.name} (away)",
        f"Competition: {competition}",
        f"Kickoff: {kickoff:%A} {kickoff:%Y-%m-%d} at {kickoff:%H:%M} UTC",
        f"Now: {now.astimezone(UTC):%Y-%m-%d %H:%M} UTC",
        "",
        "For each team find the Team News that changes how it will play in this Match: players who are out"
        " (injury or suspension), doubtful, returning, expected to be rotated, or on a notable hot or cold streak."
        " Also check whether the official starting lineup has been published yet.",
        "",
        "Sources:",
        "- Prefer official club sites, league and competition sites, BBC Sport, ESPN, Sky Sports and reports of the"
        " managers' pre-match press conferences.",
        "- Never use FotMob (fotmob.com) or SofaScore (sofascore.com), not even as a search result to read.",
        *reading,
        "",
        "Rules:",
        f"- Use at most {MAX_SEARCHES_PER_TEAM} web searches per team.",
        f"- Report at most {MAX_FACTORS_PER_TEAM} News Factors per team, ranked by importance (most important first)."
        " Leave out news that would not change the team's level.",
        "- Every News Factor needs at least one source URL you actually read; leave out anything you cannot source.",
        "- For each News Factor, resolve every date into misses_match: compare return dates and suspension lengths"
        " with the kickoff date above, and use yes, likely, no or n/a.",
        "- For an absence, count how many of the team's last 6 matches the player has missed.",
        "- Once a team's official starting lineup is published, set lineup_confirmed and, for each News Factor about"
        " one player, whether that player is in the starting XI.",
        "- Keep each summary to one or two plain sentences of fact.",
        "- Do not give probabilities or predictions.",
        "- Do not invent news. If a team has no relevant news, return an empty list of News Factors for it.",
    ]
    return "\n".join(lines)


def clean(dossier: NewsDossier) -> NewsDossier:
    """Drop factors without a usable source URL (FotMob/SofaScore URLs don't count), keep the first
    MAX_FACTORS_PER_TEAM, and clamp matches missed to 0–6."""
    kept: list[NewsFactor] = []
    for factor in dossier.factors:
        sources = [url for url in factor.sources if _allowed(url)]
        if not sources:
            continue
        missed = factor.matches_missed_of_last_6
        if missed is not None:
            missed = min(max(missed, 0), 6)
        kept.append(factor.model_copy(update={"sources": sources, "matches_missed_of_last_6": missed}))
    return dossier.model_copy(update={"factors": kept[:MAX_FACTORS_PER_TEAM]})


def _allowed(url: str) -> bool:
    parts = urlsplit(url.strip())
    host = (parts.hostname or "").lower()
    if parts.scheme not in ("http", "https") or not host:
        return False
    return not any(host == domain or host.endswith("." + domain) for domain in FORBIDDEN_DOMAINS)
