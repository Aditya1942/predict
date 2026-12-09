# Source failures, cache lifetimes and re-runs

Type: grilling
Status: resolved
Assignee: Aditya Parmar
Blocked by: 11

## Question

Three related policies, decided together:

1. **Source failures:** API-Football, Claude and Kev skip with a warning. The fixture source falls back to Claude, then stops. Still open: when football-data.co.uk (results/xG) or the UEFA API is down, does the Prediction run on stale cached fits with a warning, or stop? How old can a stale fit be?
2. **Cache lifetimes:** how long to keep each of football-data.org fixtures/team lists, live score, football-data.co.uk CSVs, UEFA results, league fits + League Strength (`~/.predict/cache/fits/`, per [Module layout and what to carry from v1](11-module-layout.md)), News Dossier, Kev scores, API-Football id + Second Opinion. Plus what `--fresh`-style override exists.
3. **Re-runs:** re-predicting already appends a history entry. Does it reuse the cached News Dossier, or re-research after lineups drop? In play, is only the score/minute refreshed?

## Answer

User, 2026-12-09 (grilling). v1 reference: dossier 6 h, co.uk CSV 7 d / current season 6 h.

1. **Stats source down** (football-data.co.uk, UEFA API): use last cached fit, no age cap; warning names source + fit as-of date and age. Stop only on cold cache (no fit for that league ever).
2. **Results caches:** past-season CSVs + UEFA results forever; current season co.uk 6 h, UEFA 24 h. Refit only when latest result date changes (fit cache key).
3. **football-data.org:** fixture list 1 h; team lists 7 d, any age allowed as stale fallback (Claude fixture fallback name mapping); live score/minute never cached.
4. **News Dossier:** 6 h; cached dossier without `lineup_confirmed` ignored once kickoff ≤75 min away → re-research. Kev scores cached by dossier hash.
5. **API-Football:** fixture id forever; Second Opinion 6 h.
6. **Override:** one `--fresh` bypasses live caches only (fixtures, dossier, Kev scores, Second Opinion), never CSVs/fits. Full reset = delete `~/.predict/cache/`. Spelling → [CLI flags](16-cli-flags.md).
7. **Re-runs:** always append history (unchanged). In play: score/minute fresh; cached dossier + Second Opinion reused; Conclusion always rewritten. Claude fixture-fallback results never cached.
8. **Eviction:** none; manual wipe.
