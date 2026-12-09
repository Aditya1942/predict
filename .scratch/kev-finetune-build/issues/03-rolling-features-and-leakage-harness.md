# 03: Rolling features and leakage harness

Spec: `docs/superpowers/specs/2026-12-08-kev-finetune.md`.

**What to build:** `features.build` turns the Matches frame into a Point-in-time features frame saved as one immutable Parquet per snapshot, with rolling form, Deep Share, PPDA, rest days and de-vigged market odds, guarded by leakage tests on a synthetic league.

**Blocked by:** 01 Historical fetch and Match join

**Status:** done

- [x] Rolling 5 and 10 means of npxG, npxGA, goals for/against over the team's own league Matches, any venue, carried across seasons, each with count `n`
- [x] Deep Share over the 10-Match window; PPDA as ratio of sums, own and allowed, placeholder rows excluded
- [x] Rest days since last league Match, capped at 14; pre-match odds proportionally de-vigged, missing → null
- [x] Only Matches dated strictly before the Match's date contribute (same-day games excluded); missing history is null + `n`
- [x] Leakage tests on a synthetic 2-season league: truncation (full history vs history cut at Match date) and perturbation (randomised future results) leave features unchanged
- [x] Rebuilding features from the same snapshot gives the same Parquet hash

## Progress (2026-12-08)

- Built: `kevfit.features` (`build`, `save`, `store_path`, `file_hash`), `kevfit build` CLI. 38 columns: ids, per side `n_5/n_10`, npxG/npxGA/goals for/against means over 5 and 10, `deep_share_10`, `ppda_10`, `ppda_allowed_10`, `rest_days`; `market_p_home/draw/away/over_2_5`.
- Choices made in building: PPDA and Deep Share use the 10-Match window. `n_<N>` counts Matches in the window; Understat means skip Matches without Understat data (gap seasons, placeholder) and are null when none in the window has it. A team twice on one date is refused (makes "earlier rows" = "strictly earlier date").
- Feature file is `features/<snapshot>-v<FEATURE_VERSION>.parquet` (spec said `<snapshot>.parquet`): tickets 04/05 add columns on the same snapshot, so the file name carries a version; identical content may be re-saved, different content under one version is refused.
- Leakage tests on a synthetic 6-team, 2-season league with same-day games: truncation and perturbation on 27 sampled Matches (incl. first and last), plus a control proving past perturbation does move features. Hand-checked values on a 4-Match fixture. Rebuild → same Parquet hash.
- Real build on snapshot `439f6ec3a5c5`: 21,589 × 38 in under 1 s. (Correction: names are mapped per league over all seasons, so a team keeps one name across seasons; teams absent from the Understat seasons on disk keep their football-data name everywhere. No history split.)
