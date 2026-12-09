"""team_news: Match -> Team News + nudge (spec §8). Hides the Claude research prompt (+ optional Obscura MCP),
the Kev client + questions, the nudge tables, and the dossier / Kev-score caches. Never stops a Prediction.

CONTRACT (other modules build against this; implement behind it):
"""

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from predict.claude import ClaudeRunner
from predict.find import Match
from predict.goals import Nudge
from predict.schema import TeamNews, Warning


@dataclass(frozen=True)
class TeamNewsResult:
    news: TeamNews
    nudge: Nudge
    kev_model: str | None  # None when Kev was not used
    warnings: tuple[Warning, ...] = ()


# KevClient: the Kev seam (httpx / fake), defined here by the implementation. `build()` constructs the real one as
# `HttpKev(base_url: str, client: httpx.Client)`.


def team_news(
    match: Match,
    now: datetime,
    *,
    claude: ClaudeRunner,
    kev: "KevClient",  # noqa: F821
    cache_dir: Path,
    fresh: bool,
    obscura_path: str,
) -> TeamNewsResult:
    raise NotImplementedError
