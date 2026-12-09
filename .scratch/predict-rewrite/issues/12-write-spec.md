# Write the rewrite spec

Type: task
Status: resolved
Assignee: Aditya Parmar
Blocked by: 05, 06, 07, 08, 09, 10, 11, 15, 16

## Question

AFK: assemble every resolved decision into `docs/specs/<date>-predict-rewrite.md`, supersede or amend ADR 0001 if the decisions changed it, and confirm `GLOSSARY.md` matches. Done when nothing in the spec is left to decide.

## Answer

Done 2026-12-09 (AFK). Spec: `docs/specs/2026-12-09-predict-rewrite.md` (15 sections + build slices). ADR 0001 amended in place: three Markets, DC fit + League Strength, no scoring, Second Opinion; rule unchanged. `GLOSSARY.md` intro line updated; terms already matched.

Spec-writer syntheses (no new decisions, flag if wrong):
- `team_news.factors[]` = dossier fields + Kev level probs/P(start) + display fields (`affects`, `direction`, `level` = most likely Kev level), so history can redraw (tickets 08 + 09).
- `match.status/score/minute` added to schema for In-play Predictions (ticket 10).
- Conclusion failure → `conclusion: null` + warning (map's "Claude failure → warn, carry on").
- Left to build: football-data.org live minute on free, threading, `[api_football]` aliases, Understat return.
