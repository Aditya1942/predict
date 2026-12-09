# Champions League cross-league strength

Type: grilling
Status: resolved
Assignee: Aditya Parmar
Blocked by: 03, 05

## Question

How does the goals model rate two teams from different leagues in a Champions League Match: ClubElo-style rating to scale league-relative attack/defence, league coefficients, pooled cross-league Dixon-Coles over all covered competitions, or another option from the stats-sources research? What happens for clubs outside the top-5 leagues?

## Answer

User, 2026-12-09 (grilling). Champions League Match = two-stage, no ClubElo:

1. **Team Strength**: each club's α/β from its own domestic league's Dixon-Coles fit ([Goals model](05-goals-model.md)).
2. **Non-top-5 clubs** (PT, NL, BE, SC, TR, GR, plus football-data.co.uk "extra" leagues such as AT, CH, DK): same per-league fit, goals only. A club whose league has no data is rated from its UEFA results alone, shrunk toward the weakest league's prior; the Prediction prints a warning.
3. **League Strength**: one attack shift and one defence shift per league, fitted on all UEFA club-competition results (UCL, UEL, UECL, qualifiers; UEFA API), last 3 seasons, same ξ decay, goals only (no free UEFA xG). Domestic α/β stay fixed in this fit.
4. **Home advantage**: one UEFA γ fitted on UEFA matches; final = neutral, γ = 1.
5. **ρ**: fitted on UEFA matches.
6. Grid + Markets as for league Matches. Same-league UCL Matches take the same path (the shifts cancel out).
7. **Context** (first-leg score, aggregate, dead rubbers): never changes a %; Claude may mention it in Team News / Conclusion.

Dropped: ClubElo (API dead, second rating system), joint all-league MLE (too many params, unstable).
Glossary: added **League Strength**.
