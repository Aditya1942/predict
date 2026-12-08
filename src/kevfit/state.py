"""Features + Matches -> Kev records: one per Match, a nested State and four questions (`result`, `home_xg`, `away_xg`,
`over_2_5`), guarded by the 512-token length gate.

The State carries no team names, dates or seasons (pretraining-memory leakage) unless the `names` ablation asks for
names. Every value is rounded here once (`fields`), and LightGBM reads the same rounded columns.
"""

import bisect
import json
import math
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import polars as pl

from kevfit.splits import Split, seasons_of
from predict.domain import Competition

MAX_STATE = 512
# The tokenizer kev's admission check uses (kev.suite.ADMISSION_TOKENIZER at KEV_REF).
TOKENIZER = ("Qwen/Qwen3.5-4B-Base", "1001bb4d826a52d1f399e183466143f4da7b741b")
RECORD_SPLITS: tuple[Split, ...] = ("train", "calibration", "development", "test")

TIER_BOUNDS = (0.75, 1.25, 1.75, 2.5)
TIER_CRITERIA = [
    "Below 0.75 xG",
    "0.75 to below 1.25 xG",
    "1.25 to below 1.75 xG",
    "1.75 to below 2.5 xG",
    "2.5 xG or more",
]
_STOPPAGE = "after 90 minutes plus stoppage time"
RESULT = {
    "type": "choice",
    "instructions": "Predict the full-time result of this football match from the pre-match state.",
    "criteria": {
        "home": f"Home team wins {_STOPPAGE}",
        "draw": f"Level {_STOPPAGE}",
        "away": f"Away team wins {_STOPPAGE}",
    },
}
OVER_2_5 = {
    "type": "noul",
    "instructions": f"Will this football match have 3 or more goals in total {_STOPPAGE}?",
    "criteria": {"true": "3 or more goals in total", "false": "2 or fewer goals in total"},
}


def _xg_question(side: str) -> dict[str, Any]:
    return {
        "type": "score",
        "instructions": f"Predict the {side} team's expected goals (Understat xG, penalties included) in this football "
        "match from the pre-match state.",
        "criteria": TIER_CRITERIA,
    }


QUESTIONS = {"result": RESULT, "home_xg": _xg_question("home"), "away_xg": _xg_question("away"), "over_2_5": OVER_2_5}

# State layout: (path inside the block, features column, decimals; 0 = integer). Side blocks read `<side>_<column>`.
# Window blocks are nested (`last_5: {matches: …}`) because flat `npxg_for_last_10` keys cost ~60 more tokens.
_SIDE = (
    (("pi_home",), "pi_home", 2),
    (("pi_away",), "pi_away", 2),
    (("last_5", "matches"), "n_5", 0),
    (("last_5", "npxg_for"), "npxg_5", 2),
    (("last_5", "npxg_against"), "npxga_5", 2),
    (("last_5", "goals_for"), "gf_5", 2),
    (("last_5", "goals_against"), "ga_5", 2),
    (("last_10", "matches"), "n_10", 0),
    (("last_10", "npxg_for"), "npxg_10", 2),
    (("last_10", "npxg_against"), "npxga_10", 2),
    (("last_10", "goals_for"), "gf_10", 2),
    (("last_10", "goals_against"), "ga_10", 2),
    (("last_10", "deep_share"), "deep_share_10", 2),
    (("last_10", "ppda"), "ppda_10", 1),
    (("last_10", "ppda_allowed"), "ppda_allowed_10", 1),
    (("rest_days",), "rest_days", 0),
)
_DIXON_COLES = (
    ("goals_home", "dc_lambda_home", 2),
    ("goals_away", "dc_lambda_away", 2),
    ("p_home", "dc_p_home", 2),
    ("p_draw", "dc_p_draw", 2),
    ("p_away", "dc_p_away", 2),
    ("p_over_2_5", "dc_p_over_2_5", 2),
)
_MARKET = (
    ("p_home", "market_p_home", 2),
    ("p_draw", "market_p_draw", 2),
    ("p_away", "market_p_away", 2),
    ("p_over_2_5", "market_p_over_2_5", 2),
)


@dataclass(frozen=True)
class Variant:
    """Ablation switches. `name` labels the JSONL directory."""

    market: bool = True
    dixon_coles: bool = True
    names: bool = False

    @property
    def name(self) -> str:
        parts = [p for p, off in (("no-market", not self.market), ("no-dc", not self.dixon_coles)) if off]
        parts += ["names"] if self.names else []
        return "-".join(parts) or "main"


def variant_of(options: dict[str, Any]) -> Variant:
    """A Run's State variant from its experiments TOML (`market`, `dixon_coles`, `names`)."""
    return Variant(
        market=bool(options.get("market", True)),
        dixon_coles=bool(options.get("dixon_coles", True)),
        names=bool(options.get("names", False)),
    )


MAIN = Variant()
VARIANTS = {v.name: v for v in (MAIN, Variant(market=False), Variant(dixon_coles=False), Variant(names=True))}


def _columns(variant: Variant) -> list[tuple[str, int]]:
    """Every (features column, decimals) the State of `variant` reads."""
    cols = [(f"{side}_{col}", d) for side in ("home", "away") for _, col, d in _SIDE]
    cols += [(col, d) for _, col, d in _DIXON_COLES] if variant.dixon_coles else []
    cols += [(col, d) for _, col, d in _MARKET] if variant.market else []
    return cols


def fields(features: pl.DataFrame, variant: Variant = MAIN) -> pl.DataFrame:
    """`match_id`, `league` and every State value, rounded as the State shows it (integers as Int64). LightGBM's
    inputs are exactly these columns (plus names under the `names` variant, which LightGBM does not use)."""
    exprs = [pl.col(c).cast(pl.Int64) if d == 0 else pl.col(c).cast(pl.Float64).round(d) for c, d in _columns(variant)]
    keep = ["match_id", "league"] + (["home", "away"] if variant.names else [])
    return features.select(*keep, *exprs)


def _value(v: Any) -> Any:
    return None if v is None or (isinstance(v, float) and math.isnan(v)) else v


def state(row: dict[str, Any], variant: Variant = MAIN) -> dict[str, Any]:
    """The nested State for one `fields` row. Key order: league, home, away, dixon_coles, market."""

    def side(name: str) -> dict[str, Any]:
        block: dict[str, Any] = {"team": row[name]} if variant.names else {}
        for path, col, _ in _SIDE:
            inner = block
            for key in path[:-1]:
                inner = inner.setdefault(key, {})
            inner[path[-1]] = _value(row[f"{name}_{col}"])
        return block

    out: dict[str, Any] = {"league": Competition(row["league"]).display, "home": side("home"), "away": side("away")}
    if variant.dixon_coles:
        out["dixon_coles"] = {key: _value(row[col]) for key, col, _ in _DIXON_COLES}
    if variant.market:
        out["market"] = {key: _value(row[col]) for key, col, _ in _MARKET}
    return out


def tier(xg: float) -> int:
    """0-based xG Tier: <0.75, 0.75–1.25, 1.25–1.75, 1.75–2.5, ≥2.5 (lower bound inclusive)."""
    return bisect.bisect_right(TIER_BOUNDS, xg)


def _result(home_goals: int, away_goals: int) -> str:
    return "home" if home_goals > away_goals else "away" if home_goals < away_goals else "draw"


def labelled(features: pl.DataFrame, matches: pl.DataFrame, split: Split) -> pl.DataFrame:
    """The split's Matches that can carry a record: Understat xG on both sides (a league-season without Understat
    yields none). Columns: features + `home_goals`, `away_goals`, `home_xg`, `away_xg`."""
    if split not in RECORD_SPLITS:
        raise ValueError(f"the {split} split has no records")
    outcome = matches.select("match_id", "home_goals", "away_goals", "home_xg", "away_xg")
    return (
        features.filter(pl.col("season").is_in(seasons_of(split)))
        .join(outcome, on="match_id", how="left", maintain_order="left")
        .filter(pl.col("home_xg").is_not_null() & pl.col("away_xg").is_not_null())
    )


def records(
    features: pl.DataFrame, matches: pl.DataFrame, split: Split, variant: Variant = MAIN
) -> Iterator[dict[str, Any]]:
    """Kev records for `split`, in features order. `_meta.id` is the match_id (kev keeps a record's own `_meta`)."""
    part = labelled(features, matches, split)
    values = fields(part, variant)
    for row, out in zip(values.iter_rows(named=True), part.iter_rows(named=True), strict=True):
        goals = out["home_goals"] + out["away_goals"]
        labels = {
            "result": _result(out["home_goals"], out["away_goals"]),
            "home_xg": tier(out["home_xg"]),
            "away_xg": tier(out["away_xg"]),
            "over_2_5": goals >= 3,
        }
        yield {
            "state": state(row, variant),
            "questions": {qid: q | {"label": labels[qid]} for qid, q in QUESTIONS.items()},
            "_meta": {"id": row["match_id"]},
        }


# --- kev render + length gate ------------------------------------------------------------------------------------


def render(v: Any, indent: int = 0) -> str:
    """kev.api.render at KEV_REF (Apache-2.0, jaredpalmer/kev): flattens the State into the text Kev reads."""
    pad = "  " * indent
    if v is None:
        return ""
    if isinstance(v, (str, int, float, bool)):
        return str(v)
    if isinstance(v, list):
        return "\n".join(f"{pad}- {x if isinstance(x, str) else render(x, indent + 1).lstrip()}" for x in v)
    return "\n".join(
        f"{pad}{k}:\n{render(x, indent + 1)}" if isinstance(x, (dict, list)) else f"{pad}{k}: {render(x)}"
        for k, x in v.items()
    )


Counter = Callable[[str], int]


def qwen_counter() -> Counter:
    """State tokens as kev counts them: the <state> token + the Qwen3.5-4B-Base tokens of the rendered State.
    Downloads only `tokenizer.json` (~10 MB) at the pinned revision on first use."""
    import re

    from huggingface_hub import hf_hub_download
    from tokenizers import Tokenizer

    name, revision = TOKENIZER
    tok = Tokenizer.from_file(hf_hub_download(name, "tokenizer.json", revision=revision))
    special = re.compile(r"<\|([A-Za-z0-9_]+)\|>")  # kev.model.user_tokens: control tokens cannot be forged
    return lambda text: 1 + len(tok.encode(special.sub(r"<¦\1¦>", text), add_special_tokens=False).ids)


class StateTooLong(ValueError):
    pass


@dataclass(frozen=True)
class Lengths:
    n: int
    max: int
    p99: int
    longest: str  # match_id


def gate(recs: list[dict[str, Any]], count: Counter, limit: int = MAX_STATE) -> Lengths:
    """Fail if any rendered State exceeds `limit` tokens; otherwise the length summary."""
    if not recs:
        return Lengths(0, 0, 0, "")
    sizes = [count(render(r["state"])) for r in recs]
    over = [(r["_meta"]["id"], n) for r, n in zip(recs, sizes, strict=True) if n > limit]
    if over:
        raise StateTooLong(f"{len(over)} States exceed {limit} tokens, e.g. {over[:3]}")
    ordered = sorted(sizes)
    worst = max(range(len(sizes)), key=sizes.__getitem__)
    return Lengths(
        len(sizes),
        ordered[-1],
        ordered[min(len(ordered) - 1, math.ceil(0.99 * len(ordered)) - 1)],
        recs[worst]["_meta"]["id"],
    )


# --- train xG Tier statistics -------------------------------------------------------------------------------------


@dataclass(frozen=True)
class TierStats:
    """Per xG question: train frequency of each tier and mean xG inside it (m_k, for continuous xG = Σ p_k m_k)."""

    frequency: dict[str, list[float]]
    mean_xg: dict[str, list[float]]
    n: int


def tier_stats(features: pl.DataFrame, matches: pl.DataFrame) -> TierStats:
    train = labelled(features, matches, "train")
    if not train.height:
        raise ValueError("no train Matches with Understat xG: fetch the Understat train seasons (2015/16–2022/23)")
    freq: dict[str, list[float]] = {}
    means: dict[str, list[float]] = {}
    for qid, col in (("home_xg", "home_xg"), ("away_xg", "away_xg")):
        xg = train[col].to_list()
        tiers = [tier(x) for x in xg]
        freq[qid] = [tiers.count(k) / len(tiers) for k in range(len(TIER_CRITERIA))]
        means[qid] = []
        for k in range(len(TIER_CRITERIA)):
            inside = [x for x, t in zip(xg, tiers, strict=True) if t == k]
            if not inside:
                raise ValueError(f"{qid}: no train Match in xG Tier {k}")
            means[qid].append(sum(inside) / len(inside))
    return TierStats(freq, means, train.height)


def continuous_xg(probabilities: list[float], mean_xg: list[float]) -> float:
    return sum(p * m for p, m in zip(probabilities, mean_xg, strict=True))


# --- JSONL output -------------------------------------------------------------------------------------------------


def jsonl_dir(root: Path, snapshot: str, feature_version: int, variant: Variant) -> Path:
    return root / "kev" / f"{snapshot}-v{feature_version}" / variant.name


def write(
    features: pl.DataFrame, matches: pl.DataFrame, out: Path, count: Counter, variant: Variant = MAIN
) -> dict[str, Any]:
    """Write `<split>.jsonl` for train/calibration/development/test plus `build.json` (counts, lengths, tier stats).
    Every record passes the gate before anything is written."""
    by_split = {s: list(records(features, matches, s, variant)) for s in RECORD_SPLITS}
    lengths = {s: gate(recs, count, MAX_STATE) for s, recs in by_split.items()}
    stats = tier_stats(features, matches)
    out.mkdir(parents=True, exist_ok=True)
    for s, recs in by_split.items():
        tmp = out / f"{s}.jsonl.part"
        tmp.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in recs), encoding="utf-8")
        tmp.replace(out / f"{s}.jsonl")
    summary = {
        "variant": variant.name,
        "max_state": MAX_STATE,
        "tokenizer": list(TOKENIZER),
        "splits": {
            s: {
                "records": lengths[s].n,
                "max_tokens": lengths[s].max,
                "p99_tokens": lengths[s].p99,
                "longest": lengths[s].longest,
            }
            for s in RECORD_SPLITS
        },
        "tiers": {
            "criteria": TIER_CRITERIA,
            "train_n": stats.n,
            "frequency": stats.frequency,
            "mean_xg": stats.mean_xg,
        },
    }
    (out / "build.json").write_text(json.dumps(summary, indent=2) + "\n")
    return summary
