# Goals model: which parametric pieces

Type: grilling
Status: resolved
Assignee: Aditya Parmar
Blocked by: 03, 13

## Question

From the research doc §2, what exactly produces Projected Goals and the score grid for league Matches: time-decayed Dixon-Coles (ξ value, window, fitted per Prediction or cached) on goals, xG, or a blend; role of π-ratings (strength input, tie-break, or dropped); Dixon-Coles τ vs bivariate Poisson for the grid; handling of promoted teams and early season. Output: one formula chain from data to the three Markets.

## Answer

User, 2026-12-09 (grilling). Formula chain for one league Match:

1. **Data**: the league's Matches, last 3 seasons (football-data.co.uk).
2. **Fit target** per Match: 0.7·xG + 0.3·goals where xG exists (2026/27), goals otherwise. Fractional targets in a weighted Poisson likelihood.
3. **Fit**: time-decayed Dixon-Coles MLE per league: attack αᵢ, defence βᵢ, home advantage γ; Match weight exp(−ξ·age), ξ = 0.0019/day (DC 1997 optimum, half-life ≈ 1 yr; untuned, named param). Ridge shrinkage toward a prior: league average for established teams; for promoted teams, the mean first-season params of past promoted teams (learned from the window). Covers promoted teams + early season in one mechanism.
4. **ρ**: fitted per league on real goals only.
5. **Projected Goals**: λ = αₕ·βₐ·γ, μ = αₐ·βₕ; Kev nudge applies here ([Team News pipeline](07-team-news-pipeline.md)).
6. **Score grid**: Dixon-Coles τ (not bivariate Poisson).
7. **Markets**: Match Result = grid sums H/D/A; Total Goals 1.5 / 2.5 = grid sums over total goals vs Line.
8. **Cadence**: one fit per league, cached, refit when new results land (lifetime still fog).

Dropped: π-ratings (second strength system needs an untunable blend), v1 ratio ratings (season + 6-match form), Elo nudge, fixed promoted multipliers (×0.85 / ×1.15).
Glossary: Season Strength + Form → **Team Strength**.
Left to [Champions League cross-league strength](06-champions-league-strength.md): UCL Matches, cross-league scaling, neutral venues.
ADR 0001 says "season xG, form" + BTTS/Team Goals: amend in [Write the rewrite spec](12-write-spec.md).
