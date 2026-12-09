# Get an API-Football key

Type: task
Status: resolved
Assignee: Aditya Parmar
Blocked by:

## Question

HITL checklist: sign up at https://dashboard.api-football.com (free plan), copy the key, add `API_FOOTBALL_KEY=...` to `~/.predict/.env`. Record plan limits shown on the dashboard. Then verify (one call each): `/fixtures?date=<a matchday within ±1 day>` returns top-5/UCL fixtures, and `/predictions?fixture=<one of them>` returns `percent` on the free plan for 2026/27 (research found conflicting reports). Record whether free is enough or Pro ($16/mo) is needed. Unblocks real-response checks in the output prototype.

## Answer

Done 2026-12-09. Key in `~/.predict/.env` (`API_FOOTBALL_KEY`, chmod 600). Dashboard: plan Free, 100 req/day, active to 2027-12-08. Raw responses: `assets/api-football/`.

- `/fixtures?date=` works only for **today −2 … today** (2026-12-07…09 on 12-09). Tomorrow → error "Free plans do not have access to this date". ⇒ on Free, no Match can be found before its matchday. Research's "±1 day" was wrong: no future dates at all.
- `season=2026` blocked for `/fixtures?league=&next=` and `/injuries?league=&season=` ("try 2022–2024"). Free = by-date and by-fixture-id only.
- By fixture id (2026/27 UCL Arsenal v Real Madrid, id 1635610) all work on Free:
  - `/predictions` → `percent` home 45% / draw 45% / away 10% (multiples of 5 confirmed); `under_over` "+1.5" (= Over 1.5, says nothing on 2.5); `goals` home/away "-3.5"; `advice` combo string.
  - `/injuries?fixture=` → 5 rows, player + type (Missing Fixture) + reason (Thigh Injury, Broken Leg, Off the Roster, Knee Injury - ACL).
  - `/fixtures/lineups` → confirmed XI + formation (checked on a live Match).
- `/teams?search=Arsenal` → 25 hits; id 42 = Arsenal England. Needs a country/league filter.
- Free enough? Only for matchday-only Predictions. Any earlier Prediction (or fixture lookup ahead) needs Pro ($16/mo). Choice → [API-Football plan: Free or Pro](14-api-football-plan.md).
