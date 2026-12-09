# Output prototype: Markets, Second Opinion, Conclusion

Type: prototype
Status: resolved
Assignee: Aditya Parmar
Blocked by: 01, 04

## Question

What does one Prediction look like in the terminal: three Markets with our % and Pick, Second Opinion beside them where it maps, Team News highlights, key stats, then the Conclusion. Build a rough rich-rendered mock from a real API-Football response and react to it.

## Answer

User, 2026-12-09 (prototype). Prototype: `.scratch/predict-rewrite/prototype/output_variants.py` + `prediction-sample.json` on branch `prototype/output-json` (pushed, never merged).

- **Output is JSON first.** Each Prediction is one JSON document: the later API response, and the Prediction History JSON body ([Prediction History: what and where](08-prediction-history.md)). The terminal view only parses and renders that JSON; it never reads pipeline objects.
- **CLI:** renders the view by default; `--json` prints the raw document.
- **Schema v1** (`schema_version: 1`): `id`, `made_at`; `match` {competition, competition_name, home, away, kickoff ISO UTC, source_ids}; `markets[]` = list of `{market: match_result|total_goals, line?, probabilities{home/draw/away | over/under} as 0–1 floats, pick}` (a list, so new Lines don't change the schema); `projected_goals` {stats, final, team_news_multiplier}; `second_opinion` {source, status, `markets[]` in our shape (O/U `probabilities: null` + `pick` over/under/null), advice, raw}; `team_news` {lineups {status, expected_at}, `factors[]` {team home/away, text, affects, direction, level, sources[]}}; `key_stats` per side; `conclusion`; `warnings[]` {source, message}; `versions`.
- **Terminal view = variant A:** header (Match, Competition, kickoff, #id, made_at) → Markets table (Market | Ours | Pick | Second Opinion) → Projected Goals line (final, stats, multipliers) → Team News panel with source URLs inline → Key stats panel → Conclusion panel → warnings. O/U Second Opinion with no % shows its pick only, "—" when it doesn't map to the Line. User didn't name a variant; A is the one with both the Key stats panel and inline URLs, which the user chose to keep.
