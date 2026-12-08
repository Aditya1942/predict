"""`kevfit` command line."""

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

import httpx
import polars as pl

from kevfit import features, kevmodel, matches, report, runs, state
from kevfit.paths import LEAGUES, SEASONS, home, raw_dir
from kevfit.reference import PREDICTORS
from kevfit.sources import Fetcher
from kevfit.splits import Split, seasons_of
from predict.domain import Competition
from predict.errors import SourceError

_USER_AGENT = "kevfit/0.1 (offline research)"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="kevfit")
    sub = parser.add_subparsers(dest="command", required=True)
    fetch = sub.add_parser("fetch", help="download raw Understat + football-data.co.uk league-seasons")
    fetch.add_argument("--refresh", action="store_true", help="re-download files already in the raw cache")
    fetch.add_argument("--league", choices=[c.value for c in LEAGUES], action="append")
    fetch.add_argument("--season", type=int, choices=SEASONS, action="append")
    fetch.add_argument(
        "--wayback",
        action="store_true",
        help="take missing Understat files from Wayback Machine snapshots (Understat down since ~2026-11-19)",
    )
    sub.add_parser("matches", help="join the raw files and print the join-coverage report")
    build = sub.add_parser("build", help="build the features Parquet and the Kev JSONL for the current snapshot")
    build.add_argument(
        "--variant", choices=list(state.VARIANTS), action="append", help="Kev JSONL variant(s); default: main"
    )
    run = sub.add_parser("run", help="create a Run from experiments/<name>.toml and predict development")
    run.add_argument("name")
    predict = sub.add_parser("predict", help="predict the test season for an existing Run (once)")
    predict.add_argument("name")
    predict.add_argument("--split", choices=["test"], required=True)
    ks = sub.add_parser("kev-score", help="score a Kev Run's records locally via MLX: development drift check, or test")
    ks.add_argument("name")
    ks.add_argument("--split", choices=["development", "test"], required=True)
    rep = sub.add_parser("report", help="regenerate the results report from Run prediction files")
    rep.add_argument("--out", type=Path, default=Path("docs/kevfit-results.md"))
    for p in (run, predict, ks):
        p.add_argument("--experiments", type=Path, default=Path("experiments"))
    args = parser.parse_args(argv)
    try:
        if args.command == "fetch":
            return _fetch(args)
        if args.command == "matches":
            return _matches()
        if args.command == "build":
            return _build(args.variant or ["main"])
        if args.command == "run":
            return _run(args.experiments / f"{args.name}.toml", "development")
        if args.command == "kev-score":
            return _kev_score(args.experiments / f"{args.name}.toml", args.split)
        if args.command == "predict":
            return _run(args.experiments / f"{args.name}.toml", args.split)
        return _report(args.out)
    except (runs.RunError, SourceError, FileNotFoundError) as exc:
        print(exc, file=sys.stderr)
        return 2


def _fetch(args: argparse.Namespace) -> int:
    leagues = [Competition(v) for v in args.league] if args.league else list(LEAGUES)
    seasons = args.season or list(SEASONS)
    failures = 0
    with httpx.Client(timeout=60, headers={"User-Agent": _USER_AGENT}) as client:
        fetcher = Fetcher(client, raw_dir())
        for league in leagues:
            for season in seasons:
                got = fetcher.fetch(league, season, refresh=args.refresh, wayback=args.wayback)
                failures += len(got.failed)
                for exc in got.failed:
                    print(f"{league.value} {season}: FAILED {exc}", file=sys.stderr)
                print(f"{league.value} {season}: {', '.join(got.downloaded) or 'nothing downloaded'}")
    print(f"raw cache: {raw_dir()}")
    return 2 if failures else 0


def _matches() -> int:
    try:
        loaded = matches.load(raw_dir())
    except (SourceError, FileNotFoundError) as exc:
        print(exc, file=sys.stderr)
        return 2
    print(format_report(loaded))
    return 0


def _build(variants: list[str]) -> int:
    loaded = matches.load(raw_dir())
    built = features.build(loaded.matches)
    path = features.save(built, home(), loaded.snapshot)
    print(f"{built.height} Matches x {built.width} columns -> {path}")
    count = state.qwen_counter()
    for name in variants:
        variant = state.VARIANTS[name]
        out = state.jsonl_dir(home(), loaded.snapshot, features.FEATURE_VERSION, variant)
        try:
            summary = state.write(built, loaded.matches, out, count, variant)
        except ValueError as exc:  # StateTooLong, or no train xG yet
            print(f"{name}: {exc}", file=sys.stderr)
            return 2
        print(f"{name} -> {out}")
        for split, s in summary["splits"].items():
            print(f"  {split}: {s['records']} records, State tokens max {s['max_tokens']} p99 {s['p99_tokens']}")
        tiers = summary["tiers"]
        for qid in ("home_xg", "away_xg"):
            freq = " ".join(f"{x:.3f}" for x in tiers["frequency"][qid])
            means = " ".join(f"{x:.2f}" for x in tiers["mean_xg"][qid])
            print(f"  {qid} train tiers: frequency {freq}; mean xG {means}")
    return 0


def _run(config_path: Path, split: Split) -> int:
    config = runs.RunConfig.load(config_path)
    predictor = PREDICTORS.get(config.kind)
    if predictor is None:
        raise runs.RunError(f"unknown Run kind {config.kind!r}; known: {', '.join(sorted(PREDICTORS))}")
    loaded = matches.load(raw_dir())
    part = loaded.matches.filter(pl.col("season").is_in(seasons_of(split)))
    predictions = runs.frame(part, predictor(part, loaded.matches, split, config))
    store = runs.RunStore(home() / "runs")
    if split == "development":
        where = store.create(config, loaded.snapshot, predictions, _model_info(config.name))
    else:
        where = store.add_test(config, loaded.snapshot, predictions)
        _write_errors(store.dir(config.name), predictions, loaded.matches)
    print(f"{config.name}: {split} predictions for {predictions.height} Matches -> {where}")
    return 0


def _kev_score(config_path: Path, split: str) -> int:
    """development: MLX on the first 200 development records vs the Modal rows -> drift.json (pass needed for test).
    test: MLX on every test record (once: the output directory must not exist)."""
    config = runs.RunConfig.load(config_path)
    if config.kind != "kev":
        raise runs.RunError(f"{config.name} is a {config.kind!r} Run; kev-score scores Kev Runs")
    loaded = matches.load(raw_dir())
    variant = state.variant_of(config.options)
    data = state.jsonl_dir(home(), loaded.snapshot, features.FEATURE_VERSION, variant)
    if split == "development":
        records = kevmodel.load_jsonl(data / "development.jsonl", kevmodel.DRIFT_RECORDS)
        out = kevmodel.rows_path(config, "mlx-development").parent
        local = kevmodel.score_local(kevmodel.checkpoint(config), records, out)
        result = kevmodel.drift(kevmodel.read_rows(kevmodel.rows_path(config, "development")), local)
        kevmodel.drift_path(config).write_text(json.dumps(result, indent=2) + "\n")
        verdict = "PASS" if result["pass"] else "FAIL (no test scoring)"
        print(
            f"drift on {result['n_records']} records: max {result['max']:.4f}, mean {result['mean']:.5f} -> {verdict}"
        )
        return 0 if result["pass"] else 2
    check = kevmodel.drift_path(config)
    if not check.exists() or not json.loads(check.read_text())["pass"]:
        raise runs.RunError(f"run `kevfit kev-score {config.name} --split development` first (drift check)")
    out = kevmodel.rows_path(config, "test").parent
    if out.exists():
        raise runs.RunError(f"{out} exists; the test season is scored once")
    records = kevmodel.load_jsonl(data / "test.jsonl")
    kevmodel.score_local(kevmodel.checkpoint(config), records, out)
    print(
        f"{config.name}: {len(records)} test records scored -> {out}; next: kevfit predict {config.name} --split test"
    )
    return 0


def _model_info(name: str) -> dict | None:
    """What a predictor stored about its fitted model (LightGBM meta.json / Kev kev.json), for the manifest."""
    for file in ("meta.json", "kev.json"):
        path = home() / "models" / name / file
        if path.exists():
            return json.loads(path.read_text())
    return None


ERRORS = 100


def _write_errors(run_dir: Path, predictions: pl.DataFrame, all_matches: pl.DataFrame) -> None:
    """`errors.jsonl`: the test Matches with the worst `result` Log-Loss, with State, probabilities and outcome."""
    import math

    feats = features.build(all_matches)
    fields = state.fields(feats).join(predictions.select("match_id"), on="match_id", how="semi")
    states = {r["match_id"]: state.state(r) for r in fields.iter_rows(named=True)}
    actual = all_matches.select(
        "match_id", "home_goals", "away_goals", pl.col("home_xg").alias("xg_h"), pl.col("away_xg").alias("xg_a")
    )
    rows = []
    for r in predictions.join(actual, on="match_id").iter_rows(named=True):
        if r["p_home"] is None:
            continue
        hg, ag = r["home_goals"], r["away_goals"]
        outcome = "home" if hg > ag else "away" if ag > hg else "draw"
        loss = -math.log(max(r[f"p_{outcome}"], 1e-15))
        row = {
            "match_id": r["match_id"],
            "logloss": round(loss, 4),
            "outcome": outcome,
            "score": f"{hg}-{ag}",
            "xg": [r["xg_h"], r["xg_a"]],
            "p": {k: round(r[f"p_{k}"], 4) for k in ("home", "draw", "away")},
            "p_over": r["p_over"],
            "predicted_xg": [r["home_xg"], r["away_xg"]],
            "state": states.get(r["match_id"]),
        }
        rows.append((loss, row))
    rows.sort(key=lambda x: -x[0])
    with (run_dir / "errors.jsonl").open("w") as f:
        for _, row in rows[:ERRORS]:
            f.write(json.dumps(row) + "\n")


def _report(out: Path) -> int:
    loaded = matches.load(raw_dir())
    text = report.build(runs.RunStore(home() / "runs"), loaded.matches, loaded.snapshot)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text)
    print(f"wrote {out}")
    return 0


def format_report(loaded: matches.Loaded) -> str:
    lines = [
        f"snapshot {loaded.snapshot}: {loaded.matches.height} Matches",
        "",
        "| League | Season | football-data | Understat | matched | coverage | fd only | Understat only "
        "| placeholders |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for j in loaded.joins:
        if j.understat is None:
            lines.append(f"| {j.league} | {j.season} | {j.fdcouk} | — | — | no Understat file | — | — | — |")
            continue
        coverage = j.matched / j.understat if j.understat else 0.0
        lines.append(
            f"| {j.league} | {j.season} | {j.fdcouk} | {j.understat} | {j.matched} | {coverage:.1%} "
            f"| {len(j.fdcouk_only)} | {len(j.understat_only)} | {j.placeholders} |"
        )
    details = [(j, j.fdcouk_only, j.understat_only) for j in loaded.joins if j.fdcouk_only or j.understat_only]
    for j, fd_only, us_only in details:
        lines.append(f"\n{j.league} {j.season}: fd only {list(fd_only)}; Understat only {list(us_only)}")
    if loaded.unmapped_kept:
        lines.append(f"\nnames only in seasons without Understat (kept as-is): {list(loaded.unmapped_kept)}")
    return "\n".join(lines)


if __name__ == "__main__":
    raise SystemExit(main())
