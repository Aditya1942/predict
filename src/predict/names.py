"""Team-name helpers over `data/aliases.toml`: normalising, the [user] alias table, per-source overrides,
and fuzzy mapping of a source's names onto canonical football-data.org names (v1 thresholds)."""

import re
import tomllib
import unicodedata
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path

from rapidfuzz import fuzz

SOURCE_ACCEPT = 90.0  # a source name maps to a canonical name scoring at least this ...
SOURCE_LEAD = 5.0  # ... and leading the runner-up by this much
SOURCES = ("football_data_couk", "uefa", "api_football", "fixturedownload")

_CLUB_TOKENS = frozenset(
    {"fc", "afc", "cf", "sc", "ac", "as", "ssc", "rc", "rcd", "cd", "ud", "ca", "club", "de", "calcio", "1"}
)
_FOLD = str.maketrans({"ß": "ss", "ø": "o", "æ": "ae", "ł": "l", "đ": "d"})


def normalize(name: str) -> str:
    """Lowercase, strip accents and punctuation, drop club-form tokens (fc, ac, de, ...)."""
    folded = unicodedata.normalize("NFKD", name.lower().translate(_FOLD))
    plain = "".join(c for c in folded if not unicodedata.combining(c))
    tokens = re.sub(r"[^a-z0-9]+", " ", plain).split()
    kept = [t for t in tokens if t not in _CLUB_TOKENS]
    return " ".join(kept or tokens)


def score(a: str, b: str) -> float:
    """Fuzzy similarity 0-100 of two names, after normalising both."""
    return fuzz.WRatio(normalize(a), normalize(b))


@dataclass(frozen=True)
class Aliases:
    """`user`: normalised alias -> canonical names. `source`: source -> normalised source name -> canonical name."""

    user: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    source: Mapping[str, Mapping[str, str]] = field(default_factory=dict)

    @classmethod
    def load(cls, path: Path | None = None) -> "Aliases":
        if path is None:
            text = (resources.files("predict") / "data" / "aliases.toml").read_text(encoding="utf-8")
        else:
            text = path.read_text(encoding="utf-8")
        data = tomllib.loads(text)
        user = {normalize(alias): tuple(names) for alias, names in data.get("user", {}).items()}
        source = {s: {normalize(k): v for k, v in data.get(s, {}).items()} for s in SOURCES}
        return cls(user, source)

    def user_alias(self, text: str) -> tuple[str, ...]:
        """Canonical names the user's text is an alias for; empty when it is not an alias."""
        return self.user.get(normalize(text), ())

    def map_source_name(self, source: str, name: str, canonical: Iterable[str]) -> str | None:
        """The canonical name for a source's team name: its override, else a clear fuzzy match, else None."""
        override = self.source.get(source, {}).get(normalize(name))
        if override is not None:
            return override
        ranked = sorted(((score(name, c), c) for c in canonical), key=lambda sc: (-sc[0], sc[1]))
        if not ranked:
            return None
        top_score, top = ranked[0]
        runner_up = ranked[1][0] if len(ranked) > 1 else 0.0
        return top if top_score >= SOURCE_ACCEPT and top_score - runner_up >= SOURCE_LEAD else None

    def find_in_source(self, source: str, canonical_name: str, source_names: Iterable[str]) -> str | None:
        """The source's name for one canonical team, or None: an override pointing at it wins, else the
        source name that maps to it (`map_source_name` against the other source names' claims)."""
        names = list(source_names)
        overrides = {n: self.source.get(source, {}).get(normalize(n)) for n in names}
        for n, target in overrides.items():
            if target is not None and normalize(target) == normalize(canonical_name):
                return n
        ranked = sorted(
            ((score(n, canonical_name), n) for n in names if overrides[n] is None), key=lambda sc: (-sc[0], sc[1])
        )
        if not ranked:
            return None
        top_score, top = ranked[0]
        runner_up = ranked[1][0] if len(ranked) > 1 else 0.0
        return top if top_score >= SOURCE_ACCEPT and top_score - runner_up >= SOURCE_LEAD else None
