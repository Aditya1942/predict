# CLI flags

Type: grilling
Status: resolved
Assignee: Aditya Parmar
Blocked by: 15

## Question

The full CLI surface beyond `predict "<match>"`, `--json` and `predict history [<id>]`: Claude model override (env vs flag), spelling of the one live-cache override (scope fixed in [Source failures, cache lifetimes and re-runs](15-failures-caches-reruns.md): fixtures, dossier, Kev scores, Second Opinion; never CSVs/fits), picking a date/leg when the next Match isn't the wanted one, `predict history` filters (team, limit), and whether to skip Team News / Second Opinion on demand.

## Answer

User, 2026-12-09 (grilling). Full surface:

- `predict "<match>" [--date YYYY-MM-DD] [--fresh] [--no-news] [--json]`
- `predict history [--team <name>] [--limit N]` (default 20; team resolved like predict)
- `predict history <id> [--json]` (prints stored JSON)

1. **Claude model:** env only (`PREDICT_CLAUDE_MODEL` in `~/.predict/.env`), no flag.
2. **Live-cache override:** `--fresh`, no short form; scope per [Source failures, cache lifetimes and re-runs](15-failures-caches-reruns.md).
3. **Other Match:** `--date` picks the Match on that date inside the 14-day look-ahead; none that day → error, nothing saved. No `--leg`.
4. **History filters:** `--team`, `--limit` only; no date/Competition filters.
5. **Skipping:** `--no-news` skips Claude dossier + Kev (no nudge, warning in Prediction); Conclusion still written. No Second Opinion skip flag.
6. **Nothing else:** no `--verbose`, `--version`, `--kev-url`, `--no-history`; Kev URL + Obscura path env-only; every run saved to history.
