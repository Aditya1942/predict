# Prediction History: what and where

Type: grilling
Status: resolved
Assignee: Aditya Parmar
Blocked by:

## Question

What does each Prediction History entry hold (Match, kickoff, made-at time, three Markets, Projected Goals, nudge, Second Opinion, News Dossier, Conclusion, versions/params), where it lives (SQLite vs JSON lines under `~/.predict/`, separate from the cache), whether re-predicting a Match adds or replaces, and how the user views it (`predict history`?).

## Answer

User, 2026-12-09 (grilling):

- **Where:** SQLite `~/.predict/history.db`, its own file; caches live separately (`~/.predict/cache/`), so wiping cache never touches history. v1 `~/.predict/predict.db` (mixed `http_cache`/`predictions`/`dossiers`/`results`) left alone, no migration.
- **Entry:** columns id, Competition, home, away, kickoff, made_at (indexed lookup) + JSON body = full Prediction as shown: three Markets (% + Pick), Projected Goals pre/post nudge + multipliers, Kev level probabilities per factor, full News Dossier with URLs, Second Opinion (raw + mapped H/D/A), Conclusion text, warnings, versions (app, Claude model, Kev model, fit params, data as-of dates). Enough to redraw output exactly.
- **Re-predict:** always append, never replace; each run its own made_at; list newest first.
- **Partial runs:** saved with their warnings (Claude/Kev/Second Opinion failed). A run that never reaches a % (e.g. Match not found) saves nothing.
- **Viewing:** `predict history` lists recent (made_at, Match, kickoff, Picks; last 20; optional team filter); `predict history <id>` redraws the stored Prediction with the normal renderer, no re-fetch/recompute. Extra flags → CLI flags fog.
- **Match identity:** Competition + home + away + kickoff date, canonical team names; source fixture id stored when known, not relied on (see [Fixture source and team lookup](10-fixture-source.md)).
- **Delete/edit:** none; append-only; manual SQLite edits only.
