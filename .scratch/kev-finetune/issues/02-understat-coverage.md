# Understat coverage: per-match npxG, PPDA, deep, and a Field Tilt source

Type: research
Status: resolved
Blocked by: none

## Question

What per-team, per-Match fields does Understat expose historically for the top-5 leagues (2014/15 → 2025/26), via which endpoints (`getLeagueData` dates/teams/players, team pages, match pages), and at what rate limits? Specifically: xG, npxG, npxGA, PPDA (`ppda`, `ppda_allowed` as att/def components), `deep`/`deep_allowed`, shots, penalties. Can Field Tilt (attacking-third pass share) be computed from any Understat field, or only proxied (e.g. deep completions share)? Are there missing/abandoned matches or season gaps? Does the existing `src/predict/sources/understat.py` client cover what's needed?

## Answer

One `getLeagueData` call per league-season (60 total) gives `teams[*].history[*]` with xG/xGA, npxG/npxGA, ppda/ppda_allowed (att/def), deep/deep_allowed, h_a, date — same 19 keys 2014–2025; joins 100% to `dates` ([findings](https://github.com/Aditya1942/predict/blob/research/understat-coverage/research/findings.md)). Penalties derivable; shots only via ~21k match-page requests (skip). Gaps: Serie A 2014, Ligue 1 2014–16 unconfirmed (site down for maintenance); Ligue 1 2019/20 abandoned (279/380); Kiel–Bochum 2025-02-09 placeholder (flag rows with both PPDA = 0). Pre-2020/21 kickoffs not UTC. League games only → rest days need another fixture source. Existing client needs `history`, tz fix, permanent cache. **Field Tilt: real version impossible; proxy `deep_share` = Σdeep/Σ(deep+deep_allowed), rolled only.**
