"""Pure numerics behind `stats` (spec §7): time-decayed Dixon-Coles league fits and the League Strength fit.

Every fit is a weighted Poisson MLE (scipy L-BFGS-B, analytic gradient) with ridge shrinkage toward a prior, in log
space. ρ is fitted afterwards on real goals with λ/μ held fixed.

League fit, per Match: log λ = c + aₕ + bₐ + g, log μ = c + aₐ + bₕ. Exported α = exp(c + a) (goals against an
average defence), β = exp(b) (1 = average defence), γ = exp(g), so λ = αₕ·βₐ·γ and μ = αₐ·βₕ.

League Strength, per UEFA Match between rated clubs: log λ = log αₕ + Aₗₕ + log βₐ + Dₗₐ + g (no g when neutral),
log μ = log αₐ + Aₗₐ + log βₕ + Dₗₕ, with domestic α/β fixed. A league's net shift A − D is centred so the
leagues average zero; only differences between leagues carry meaning.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

import numpy as np
from scipy.optimize import minimize, minimize_scalar

XI = 0.0019  # time decay per day, untuned
WINDOW_SEASONS = 3
XG_WEIGHT = 0.7  # fit target = 0.7·xG + 0.3·goals where xG exists
RIDGE = 5.0  # team-parameter shrinkage toward its prior (≈ a handful of Matches of evidence)
LEAGUE_RIDGE = 5.0  # League Strength shift shrinkage toward 0
RHO_BOUNDS = (-0.3, 0.3)


# --- generic weighted Poisson fit ---


@dataclass(frozen=True)
class _Design:
    """log λ = lam_off + Σ x[lam_terms[k]], log μ = mu_off + Σ x[mu_terms[k]]; index n_params is a fixed zero."""

    n_params: int
    lam_terms: list[np.ndarray]
    mu_terms: list[np.ndarray]
    lam_off: np.ndarray
    mu_off: np.ndarray
    y_home: np.ndarray
    y_away: np.ndarray
    weight: np.ndarray


def _rates(d: _Design, x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    xz = np.append(x, 0.0)
    log_lam = d.lam_off + sum((xz[t] for t in d.lam_terms), np.zeros_like(d.lam_off))
    log_mu = d.mu_off + sum((xz[t] for t in d.mu_terms), np.zeros_like(d.mu_off))
    return log_lam, log_mu


def _poisson_fit(d: _Design, prior: np.ndarray, ridge: np.ndarray, x0: np.ndarray | None = None) -> np.ndarray:
    n = d.n_params

    def objective(x: np.ndarray) -> tuple[float, np.ndarray]:
        log_lam, log_mu = _rates(d, x)
        lam, mu = np.exp(log_lam), np.exp(log_mu)
        dev = x - prior
        nll = -np.sum(d.weight * (d.y_home * log_lam - lam + d.y_away * log_mu - mu)) + np.sum(ridge * dev**2)
        r_home = d.weight * (lam - d.y_home)
        r_away = d.weight * (mu - d.y_away)
        grad = np.zeros(n + 1)
        for t in d.lam_terms:
            grad += np.bincount(t, r_home, minlength=n + 1)
        for t in d.mu_terms:
            grad += np.bincount(t, r_away, minlength=n + 1)
        return float(nll), grad[:n] + 2.0 * ridge * dev

    start = prior.copy() if x0 is None else x0
    result = minimize(objective, start, jac=True, method="L-BFGS-B", options={"maxiter": 2000})
    return result.x


def fit_rho(lam: np.ndarray, mu: np.ndarray, home_goals: np.ndarray, away_goals: np.ndarray, weight: np.ndarray):
    """Dixon-Coles ρ maximising the weighted τ log-likelihood on real goals, λ/μ held fixed."""
    m00 = (home_goals == 0) & (away_goals == 0)
    m01 = (home_goals == 0) & (away_goals == 1)
    m10 = (home_goals == 1) & (away_goals == 0)
    m11 = (home_goals == 1) & (away_goals == 1)

    def nll(rho: float) -> float:
        tau = np.ones_like(lam)
        tau[m00] = 1 - lam[m00] * mu[m00] * rho
        tau[m01] = 1 + lam[m01] * rho
        tau[m10] = 1 + mu[m10] * rho
        tau[m11] = 1 - rho
        return -float(np.sum(weight * np.log(np.maximum(tau, 1e-10))))

    return float(minimize_scalar(nll, bounds=RHO_BOUNDS, method="bounded").x)


def decay_weights(dates: Sequence[date], reference: date) -> np.ndarray:
    return np.exp(-XI * np.array([(reference - d).days for d in dates], dtype=float))


# --- league fit ---


@dataclass(frozen=True)
class Row:
    """One played league Match from football-data.co.uk. `season` sorts chronologically within a league."""

    date: date
    season: str
    home: str
    away: str
    home_goals: int
    away_goals: int
    home_xg: float | None = None
    away_xg: float | None = None


@dataclass(frozen=True)
class LeagueFit:
    latest: date  # latest result date in the fit; the fit cache key
    gamma: float
    rho: float
    teams: dict[str, tuple[float, float]]  # source name -> (α, β)
    xg_last6: dict[str, tuple[float, float] | None]  # source name -> mean (xG for, xG against) over its last 6


def fit_league(rows: Sequence[Row], *, use_xg: bool) -> LeagueFit:
    """Time-decayed Dixon-Coles fit over the last WINDOW_SEASONS seasons in `rows` (earlier seasons only tell which
    teams were promoted). Established teams shrink toward the league average; promoted teams toward the mean
    first-season params of past promoted teams in the window."""
    seasons = sorted({r.season for r in rows})
    window = seasons[-WINDOW_SEASONS:]
    previous = {s: (seasons[i - 1] if i > 0 else None) for i, s in enumerate(seasons)}
    members: dict[str, set[str]] = {s: set() for s in seasons}
    for r in rows:
        members[r.season].update((r.home, r.away))
    games = [r for r in rows if r.season in window]
    if not games:
        raise ValueError("no results in the window")
    latest = max(r.date for r in games)
    names = sorted({t for r in games for t in (r.home, r.away)})
    index = {t: i for i, t in enumerate(names)}
    n = len(names)

    home = np.array([index[r.home] for r in games])
    away = np.array([index[r.away] for r in games])
    weight = decay_weights([r.date for r in games], latest)
    goals_h = np.array([r.home_goals for r in games], dtype=float)
    goals_a = np.array([r.away_goals for r in games], dtype=float)
    y_home, y_away = goals_h.copy(), goals_a.copy()
    if use_xg:
        for i, r in enumerate(games):
            if r.home_xg is not None and r.away_xg is not None:
                y_home[i] = XG_WEIGHT * r.home_xg + (1 - XG_WEIGHT) * r.home_goals
                y_away[i] = XG_WEIGHT * r.away_xg + (1 - XG_WEIGHT) * r.away_goals

    promotions = [
        (team, s) for s in window if previous[s] is not None for team in sorted(members[s] - members[previous[s]])
    ]
    promoted = {team for team, _ in promotions}

    c_i, g_i = 2 * n, 2 * n + 1
    design = _Design(
        n_params=2 * n + 2,
        lam_terms=[home, n + away, np.full(len(games), c_i), np.full(len(games), g_i)],
        mu_terms=[away, n + home, np.full(len(games), c_i)],
        lam_off=np.zeros(len(games)),
        mu_off=np.zeros(len(games)),
        y_home=y_home,
        y_away=y_away,
        weight=weight,
    )
    ridge = np.r_[np.full(2 * n, RIDGE), 0.0, 0.0]
    start = np.r_[np.zeros(2 * n), np.log(max(y_away.mean(), 0.1)), 0.2]
    first = _poisson_fit(design, start, ridge)

    past = [(team, s) for team, s in promotions if s != window[-1]]
    prior_a, prior_b = _first_season_prior(games, past, index, first) if past else (0.0, 0.0)
    prior = np.zeros(2 * n + 2)
    for team in promoted:
        prior[index[team]], prior[n + index[team]] = prior_a, prior_b
    x = _poisson_fit(design, prior, ridge, x0=first)

    log_lam, log_mu = _rates(design, x)
    rho = fit_rho(np.exp(log_lam), np.exp(log_mu), goals_h, goals_a, weight)
    a, b, c, g = x[:n], x[n : 2 * n], x[c_i], x[g_i]
    teams = {t: (float(np.exp(c + a[i])), float(np.exp(b[i]))) for t, i in index.items()}
    return LeagueFit(latest, float(np.exp(g)), rho, teams, _xg_last6(games, names))


def _first_season_prior(
    games: Sequence[Row], events: Sequence[tuple[str, str]], index: dict[str, int], fitted: np.ndarray
) -> tuple[float, float]:
    """Mean (a, b) of past promoted teams over their promotion season alone, every other team held at `fitted`."""
    n = len(index)
    e_index = {ev: k for k, ev in enumerate(events)}
    k_n = len(events)
    a, b, c, g = fitted[:n], fitted[n : 2 * n], fitted[2 * n], fitted[2 * n + 1]
    rows = [r for r in games if (r.home, r.season) in e_index or (r.away, r.season) in e_index]
    dummy = 2 * k_n
    lam_off, mu_off, ea_h, eb_a, ea_a, eb_h = [], [], [], [], [], []
    for r in rows:
        eh, ea = e_index.get((r.home, r.season)), e_index.get((r.away, r.season))
        hi, ai = index[r.home], index[r.away]
        lam_off.append(c + g + (0.0 if eh is not None else a[hi]) + (0.0 if ea is not None else b[ai]))
        mu_off.append(c + (0.0 if ea is not None else a[ai]) + (0.0 if eh is not None else b[hi]))
        ea_h.append(eh if eh is not None else dummy)
        eb_a.append(k_n + ea if ea is not None else dummy)
        ea_a.append(ea if ea is not None else dummy)
        eb_h.append(k_n + eh if eh is not None else dummy)
    design = _Design(
        n_params=2 * k_n,
        lam_terms=[np.array(ea_h), np.array(eb_a)],
        mu_terms=[np.array(ea_a), np.array(eb_h)],
        lam_off=np.array(lam_off),
        mu_off=np.array(mu_off),
        y_home=np.array([r.home_goals for r in rows], dtype=float),
        y_away=np.array([r.away_goals for r in rows], dtype=float),
        weight=np.ones(len(rows)),
    )
    x = _poisson_fit(design, np.zeros(2 * k_n), np.full(2 * k_n, RIDGE))
    return float(x[:k_n].mean()), float(x[k_n:].mean())


def _xg_last6(games: Sequence[Row], names: Sequence[str]) -> dict[str, tuple[float, float] | None]:
    out: dict[str, tuple[float, float] | None] = {}
    ordered = sorted(games, key=lambda r: r.date)
    for team in names:
        last = [r for r in ordered if team in (r.home, r.away)][-6:]
        if len(last) < 6 or any(r.home_xg is None or r.away_xg is None for r in last):
            out[team] = None
            continue
        xg_for = [r.home_xg if r.home == team else r.away_xg for r in last]
        xg_against = [r.away_xg if r.home == team else r.home_xg for r in last]
        out[team] = (round(float(np.mean(xg_for)), 2), round(float(np.mean(xg_against)), 2))
    return out


# --- League Strength ---


@dataclass(frozen=True)
class UefaGame:
    """One UEFA club-competition result; sides are club keys."""

    date: date
    home: str
    away: str
    home_goals: int
    away_goals: int
    neutral: bool


@dataclass(frozen=True)
class StrengthFit:
    gamma: float
    rho: float
    shifts: dict[str, tuple[float, float]]  # league -> (attack shift A, defence shift D), log scale, centred
    unrated: dict[str, tuple[float, float]]  # club -> effective (α, β) from UEFA results alone


def fit_league_strength(
    games: Sequence[UefaGame],
    rated: dict[str, tuple[float, float, str]],
    league_means: dict[str, tuple[float, float]],
) -> StrengthFit:
    """`rated`: club -> (domestic α, domestic β, league). `league_means`: league -> mean (log α, log β) of its teams.

    Shifts, γ and ρ come from Matches between two rated clubs. Every other club seen is then rated from its UEFA
    results alone, shrunk toward the weakest league's average team (shift applied)."""
    if not games:
        raise ValueError("no UEFA results in the window")
    latest = max(gm.date for gm in games)
    both = [gm for gm in games if gm.home in rated and gm.away in rated]
    leagues = sorted({rated[c][2] for gm in both for c in (gm.home, gm.away)})
    if not both:
        raise ValueError("no UEFA results between clubs with domestic ratings")
    li = {code: i for i, code in enumerate(leagues)}
    n_l = len(leagues)
    g_i, dummy = 2 * n_l, 2 * n_l + 1
    lh = np.array([li[rated[gm.home][2]] for gm in both])
    la = np.array([li[rated[gm.away][2]] for gm in both])
    log_ah = np.log([rated[gm.home][0] for gm in both])
    log_bh = np.log([rated[gm.home][1] for gm in both])
    log_aa = np.log([rated[gm.away][0] for gm in both])
    log_ba = np.log([rated[gm.away][1] for gm in both])
    neutral = np.array([gm.neutral for gm in both])
    weight = decay_weights([gm.date for gm in both], latest)
    goals_h = np.array([gm.home_goals for gm in both], dtype=float)
    goals_a = np.array([gm.away_goals for gm in both], dtype=float)
    design = _Design(
        n_params=2 * n_l + 1,
        lam_terms=[lh, n_l + la, np.where(neutral, dummy, g_i)],
        mu_terms=[la, n_l + lh],
        lam_off=log_ah + log_ba,
        mu_off=log_aa + log_bh,
        y_home=goals_h,
        y_away=goals_a,
        weight=weight,
    )
    ridge = np.r_[np.full(2 * n_l, LEAGUE_RIDGE), 0.0]
    x = _poisson_fit(design, np.zeros(2 * n_l + 1), ridge)
    log_lam, log_mu = _rates(design, x)
    rho = fit_rho(np.exp(log_lam), np.exp(log_mu), goals_h, goals_a, weight)
    attack, defence, g = x[:n_l], x[n_l : 2 * n_l], x[g_i]
    centre = (defence.mean() - attack.mean()) / 2  # A+k, D−k leaves every λ/μ unchanged
    attack, defence = attack + centre, defence - centre
    shifts = {code: (float(attack[i]), float(defence[i])) for code, i in li.items()}

    weakest = min(shifts, key=lambda code: shifts[code][0] - shifts[code][1])
    prior = (league_means[weakest][0] + shifts[weakest][0], league_means[weakest][1] + shifts[weakest][1])
    unrated = _fit_unrated(games, rated, shifts, float(g), prior, latest)
    return StrengthFit(float(np.exp(g)), rho, shifts, unrated)


def _fit_unrated(
    games: Sequence[UefaGame],
    rated: dict[str, tuple[float, float, str]],
    shifts: dict[str, tuple[float, float]],
    log_gamma: float,
    prior: tuple[float, float],
    latest: date,
) -> dict[str, tuple[float, float]]:
    def fixed(club: str) -> tuple[float, float]:
        alpha, beta, league = rated[club]
        a_shift, d_shift = shifts.get(league, (0.0, 0.0))
        return np.log(alpha) + a_shift, np.log(beta) + d_shift

    clubs = sorted({c for gm in games for c in (gm.home, gm.away) if c not in rated})
    if not clubs:
        return {}
    ci = {c: i for i, c in enumerate(clubs)}
    k = len(clubs)
    dummy = 2 * k
    rows = [gm for gm in games if gm.home in ci or gm.away in ci]
    lam_off, mu_off, t_ah, t_ba, t_aa, t_bh = [], [], [], [], [], []
    for gm in rows:
        h_fixed = fixed(gm.home) if gm.home not in ci else (0.0, 0.0)
        a_fixed = fixed(gm.away) if gm.away not in ci else (0.0, 0.0)
        lam_off.append(h_fixed[0] + a_fixed[1] + (0.0 if gm.neutral else log_gamma))
        mu_off.append(a_fixed[0] + h_fixed[1])
        t_ah.append(ci[gm.home] if gm.home in ci else dummy)
        t_ba.append(k + ci[gm.away] if gm.away in ci else dummy)
        t_aa.append(ci[gm.away] if gm.away in ci else dummy)
        t_bh.append(k + ci[gm.home] if gm.home in ci else dummy)
    design = _Design(
        n_params=2 * k,
        lam_terms=[np.array(t_ah), np.array(t_ba)],
        mu_terms=[np.array(t_aa), np.array(t_bh)],
        lam_off=np.array(lam_off),
        mu_off=np.array(mu_off),
        y_home=np.array([gm.home_goals for gm in rows], dtype=float),
        y_away=np.array([gm.away_goals for gm in rows], dtype=float),
        weight=decay_weights([gm.date for gm in rows], latest),
    )
    start = np.r_[np.full(k, prior[0]), np.full(k, prior[1])]
    x = _poisson_fit(design, start, np.full(2 * k, RIDGE))
    return {c: (float(np.exp(x[i])), float(np.exp(x[k + i]))) for c, i in ci.items()}
