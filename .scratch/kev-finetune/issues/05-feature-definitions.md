# Feature definitions and point-in-time contract

Type: grilling
Status: resolved
Assignee: aditya
Blocked by: 02, 03, 04

## Question

Exact definition of every feature: rolling 5/10/15 npxG/npxGA (team's own matches; carry across season boundary? venue splits?), Field Tilt (true vs proxy vs drop), PPDA (ratio of sums vs mean of ratios), rest days (league-only data misses UCL/cup games — accept or add fixtures source?), Pi-rating parameters (b, c, learning rates; fitted on train only?), Dixon-Coles implied lambdas/probs (refit cadence, window, half-life), de-vigged odds (pre-match vs closing). Plus the leakage test that enforces kickoff < t for all of them.

## Context from resolved research

Field Tilt → only proxy `deep_share` possible (Understat coverage). Odds: user wants odds as a feature; research recommends **pre-match** (`BbAv*`/`Avg*`) as feature, **closing** as benchmark only. DC/Elo should refit per match date (bcompany refits weekly → stale). bcompany code must be rewritten, not copied. Pre-2020/21 Understat kickoffs not UTC; take kickoff from football-data.

## Context from "Seasons, leagues and chronological split"

Warm-up 2014/15 (no records); train 2015/16–2022/23, calibration 2023/24, development 2024/25, test 2025/26. All Matches kept incl. matchday 1 and promoted teams → decide window carry-over across seasons, a "matches in window" count, null/flag encoding, and promoted-team rating init. Pi-rating / any fitted feature params fit on train seasons only. League-seasons without Understat still feed DC/Pi from football-data results. Optional: `no_crowd` flag for 2019/20–2020/21 (user declined by default).

## Answer

Resolved with user, 2026-12-08 (grilling).

- **Rolling windows**: 5 and 10 (no 15). Simple mean over team's own last N **league** Matches, any venue; carry across season boundary; each window has count `n`. Metrics: npxG, npxGA, goals for, goals against.
- **No venue splits**: home advantage lives in DC/Pi.
- **deep_share** (Field Tilt proxy, renamed; "Field Tilt" not used): Σdeep / Σ(deep+deep_allowed) over 10-Match window.
- **PPDA**: ratio of sums over window, own and allowed. Exclude placeholder rows (both PPDA = 0).
- **Rest days**: `days_since_last_league_match`, capped 14. Cup/UCL fixture source → out of scope.
- **Pi-rating**: fixed published params (λ=0.035, γ=0.7, b=10, c=3), no fitting. Per league, init 0 at 2014/15, updated after every Match. Promoted team init = mean end-of-season rating of relegated teams. No Elo.
- **Dixon-Coles features**: refit per league per match date; prior 730 days, decay ξ=0.0019/day (~1y half-life); mild L2 toward league mean; promoted team with no Matches = mean params of last season's relegated teams. Outputs λ_home, λ_away, p_H/D/A, p_over2.5.
- **Odds**: pre-match `BbAv*`/`Avg*` 1X2 + O/U 2.5, proportional de-vig; missing → null. Closing odds benchmark only.
- **Point-in-time cutoff**: only Matches with date **strictly before** this Match's date (same-day earlier games excluded).
- **Leakage tests**: (1) truncation: features on full history == features on history cut at Match date, sampled Matches; (2) perturbation: randomising future results leaves features unchanged. Cover DC, Pi, rolling, odds.
- **Missing history**: explicit null + window `n`; no imputation, no extra flag.
- **No `no_crowd` flag.**
