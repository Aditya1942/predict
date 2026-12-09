# 04: Pi-ratings

Spec: `docs/superpowers/specs/2026-12-08-kev-finetune.md`.

**What to build:** The features frame gains home and away Pi-ratings per team, updated walk-forward after every Match.

**Blocked by:** 03 Rolling features and leakage harness

**Status:** done

- [x] Fixed params λ=0.035, γ=0.7, b=10, c=3; per league; init 0 at 2014/15
- [x] Promoted team starts at the mean end-of-season rating of the relegated teams
- [x] Covered by the truncation and perturbation leakage tests
- [x] Hand-checked update on a 3-Match fixture

## Progress (2026-12-08)

- Built `kevfit.pi` (`update`, `expected_goal_difference`, `ratings`), joined into `features.build` as `home_pi_home`, `home_pi_away`, `away_pi_home`, `away_pi_away` (pre-match). FEATURE_VERSION 2.
- All Matches of one date update together after that date's features are read (same-day Matches never see each other).
- Promotion rule applies to any team not in the league's previous season (also teams returning after years away). The season's team list is treated as known at its start (fixture list); documented in the module.
- Tests: hand-checked update, signed expected goal difference, same-day isolation, promoted-team start; the synthetic leakage tests now cover Pi.
- Real build: 21,589 × 42; ratings range −1.2 to +1.75, top of 2025/26 PL plausible (Man City home 1.09, Arsenal away 0.75).
