# 01: Historical fetch and Match join

Spec: `docs/superpowers/specs/2026-12-08-kev-finetune.md`.

**What to build:** A `kevfit` command exists (as optional extras, base install unchanged). `kevfit fetch` downloads every top-5 league-season 2014/15–2025/26 from Understat and football-data.co.uk into the raw cache once (`--refresh` re-downloads), and the Matches loader joins them into one row per Match with a data snapshot hash and a join-coverage report. Reuses the CLI's cached HTTP, de-vig and team-alias helpers; never imports in the reverse direction.

**Blocked by:** None (can start immediately)

**Status:** in-progress (blocked on Understat maintenance for the last criterion)

- [x] `kevfit` package and console script with `kevfit`, `kev-mlx`, `modal` extras; `predict` never imports it; tests skip when the extra is absent
- [x] Understat per-team history parsed (xG/xGA, npxG/npxGA, PPDA att/def, deep/deep_allowed, h_a, date); placeholder rows (both PPDA = 0) flagged
- [x] football-data pre-match 1X2 and O/U 2.5 read with `BbAv*` → `Avg*` fallback; results and kickoff date taken from football-data
- [x] Join on (league, season, home, away) via shared aliases (QPR fix included); coverage per league-season reported; unmatched names stop the build naming the alias table
- [x] Snapshot hash derived from raw file content hashes; identical raw files → identical hash
- [ ] Understat Serie A 2014/15 and Ligue 1 2014/15–2016/17 re-verified live; full 60-season join rerun and its coverage recorded on this ticket
- [x] Fixture-based tests, no network

## Progress (2026-12-08)

- Built: `src/kevfit/` (`paths`, `sources.Fetcher`, `snapshot.snapshot_hash`, `matches.load`, `cli`: `kevfit fetch`, `kevfit matches`), extras in `pyproject`, tests in `tests/kevfit/` (15, no network). QPR alias added to `[source.football_data_couk]`.
- Deviation: raw downloads use plain httpx, not `CachedHttp` — the raw files are the cache and feed the snapshot hash. A source failing (e.g. Understat maintenance page) is reported and does not stop the other source.
- Allowed-side stats (xGA, npxGA, PPDA allowed, deep allowed) are not stored separately: each equals the opponent's own value in the same row (verified in the Understat coverage research).
- Football-data names only seen in seasons without Understat data keep their football-data name and are listed in the report; a name in a covered season that maps to nothing stops the build.
- Live run: all 60 football-data CSVs fetched to `~/.predict/kevfit/raw/`. **Understat still returns the "come back soon" maintenance page**, so no Understat file was fetched live. Understat 2024/25 and 2025/26 for all 5 leagues were seeded from the CLI's HTTP cache (genuine responses from 2026-10-22).
- Join on those 10 league-seasons: 100% coverage each, 0 unmatched either side; 1 placeholder (Bundesliga 2024, Kiel v Bochum) detected. Snapshot `439f6ec3a5c5`, 21,589 Matches.
- Remaining: when Understat is back, `kevfit fetch` (fetches only the missing Understat files), confirm Serie A 2014 and Ligue 1 2014–16 exist, run `kevfit matches`, fix any alias errors, record the coverage table here.
