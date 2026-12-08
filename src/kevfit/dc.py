"""Dixon-Coles, refit per league per match date (walk-forward). Features and the `dc` Reference Row.

For each date a league plays, fit on that league's Matches in the previous 730 days (strictly before the date),
weighted by exp(−ξ · days ago). Model: log λ_home = μ + home + att_h − def_a; log λ_away = μ + att_a − def_h,
with a mild L2 penalty pulling att/def toward 0 (the league mean). ρ (the low-score correction) is then fitted
alone with λ fixed. A team with no Matches in the window (promoted from outside the top flight) gets the mean
att/def of the teams that left the league after last season, or 0 if none of them is in the window.
"""

from dataclasses import dataclass

import numpy as np
import polars as pl
from scipy.optimize import minimize, minimize_scalar
from scipy.stats import poisson

WINDOW_DAYS = 730
XI = 0.0019  # time decay per day (~1 year half-life)
L2 = 1.0  # penalty on att/def, in weighted log-likelihood units
MIN_MATCHES = 30  # fewer Matches in the window -> no DC features
MAX_GOALS = 10
RHO_BOUNDS = (-0.2, 0.2)

COLUMNS = ("dc_lambda_home", "dc_lambda_away", "dc_p_home", "dc_p_draw", "dc_p_away", "dc_p_over_2_5")


@dataclass
class Fit:
    teams: dict[str, int]
    mu: float
    home: float
    att: np.ndarray
    defence: np.ndarray
    rho: float

    def params(self, team: str, fallback: tuple[float, float]) -> tuple[float, float]:
        i = self.teams.get(team)
        return fallback if i is None else (float(self.att[i]), float(self.defence[i]))


def fit(
    home: np.ndarray,
    away: np.ndarray,
    hg: np.ndarray,
    ag: np.ndarray,
    w: np.ndarray,
    teams: dict[str, int],
    start: np.ndarray | None = None,
) -> tuple[Fit, np.ndarray]:
    """home/away: team indices; returns the fit and its raw parameter vector (for warm starts)."""
    n = len(teams)

    def unpack(x):
        return x[0], x[1], x[2 : 2 + n], x[2 + n :]

    def objective(x):
        mu, h, att, de = unpack(x)
        log_lh = mu + h + att[home] - de[away]
        log_la = mu + att[away] - de[home]
        lh, la = np.exp(log_lh), np.exp(log_la)
        nll = -np.sum(w * (hg * log_lh - lh + ag * log_la - la)) + L2 * (att @ att + de @ de)
        rh, ra = w * (hg - lh), w * (ag - la)  # d loglik / d log λ
        grad = np.empty_like(x)
        grad[0] = -(rh.sum() + ra.sum())
        grad[1] = -rh.sum()
        grad[2 : 2 + n] = -(np.bincount(home, rh, n) + np.bincount(away, ra, n)) + 2 * L2 * att
        grad[2 + n :] = (np.bincount(away, rh, n) + np.bincount(home, ra, n)) + 2 * L2 * de
        return nll, grad

    x0 = start if start is not None and len(start) == 2 + 2 * n else np.zeros(2 + 2 * n)
    res = minimize(objective, x0, jac=True, method="L-BFGS-B")
    mu, h, att, de = unpack(res.x)
    lh = np.exp(mu + h + att[home] - de[away])
    la = np.exp(mu + att[away] - de[home])
    rho = _fit_rho(hg, ag, lh, la, w)
    return Fit(teams, float(mu), float(h), att.copy(), de.copy(), rho), res.x


def _tau(hg, ag, lh, la, rho):
    t = np.ones_like(lh)
    t = np.where((hg == 0) & (ag == 0), 1 - lh * la * rho, t)
    t = np.where((hg == 0) & (ag == 1), 1 + lh * rho, t)
    t = np.where((hg == 1) & (ag == 0), 1 + la * rho, t)
    return np.where((hg == 1) & (ag == 1), 1 - rho, t)


def _fit_rho(hg, ag, lh, la, w) -> float:
    def nll(rho):
        return -np.sum(w * np.log(np.clip(_tau(hg, ag, lh, la, rho), 1e-10, None)))

    return float(minimize_scalar(nll, bounds=RHO_BOUNDS, method="bounded").x)


def probabilities(lh: float, la: float, rho: float) -> tuple[float, float, float, float]:
    """(p_home, p_draw, p_away, p_over_2_5) from the corrected score matrix."""
    goals = np.arange(MAX_GOALS + 1)
    m = np.outer(poisson.pmf(goals, lh), poisson.pmf(goals, la))
    m[0, 0] *= 1 - lh * la * rho
    m[0, 1] *= 1 + lh * rho
    m[1, 0] *= 1 + la * rho
    m[1, 1] *= 1 - rho
    m /= m.sum()
    total = goals[:, None] + goals[None, :]
    return float(np.tril(m, -1).sum()), float(np.trace(m)), float(np.triu(m, 1).sum()), float(m[total >= 3].sum())


def features(matches: pl.DataFrame) -> pl.DataFrame:
    """match_id + COLUMNS (null when the window has fewer than MIN_MATCHES Matches)."""
    out: list[tuple] = []
    for _, league in matches.sort("date").group_by("league", maintain_order=True):
        out += _league(league)
    schema = {"match_id": pl.String, **dict.fromkeys(COLUMNS, pl.Float64)}
    return pl.DataFrame(out, schema=schema, orient="row")


def _league(m: pl.DataFrame) -> list[tuple]:
    dates = m["date"].to_numpy().astype("datetime64[D]")
    home_names, away_names = m["home"].to_list(), m["away"].to_list()
    hg, ag = m["home_goals"].to_numpy().astype(float), m["away_goals"].to_numpy().astype(float)
    seasons = m["season"].to_numpy()
    ids = m["match_id"].to_list()
    by_season: dict[int, set[str]] = {}
    for s, h, a in zip(seasons, home_names, away_names, strict=True):
        by_season.setdefault(int(s), set()).update((h, a))
    out: list[tuple] = []
    start_x: np.ndarray | None = None
    for day in np.unique(dates):
        today = np.flatnonzero(dates == day)
        window = np.flatnonzero((dates < day) & (dates >= day - np.timedelta64(WINDOW_DAYS, "D")))
        if len(window) < MIN_MATCHES:
            out += [(ids[i], *([None] * len(COLUMNS))) for i in today]
            continue
        names = sorted({home_names[i] for i in window} | {away_names[i] for i in window})
        teams = {t: k for k, t in enumerate(names)}
        if start_x is not None and len(start_x) != 2 + 2 * len(teams):
            start_x = None
        f, start_x = fit(
            np.array([teams[home_names[i]] for i in window]),
            np.array([teams[away_names[i]] for i in window]),
            hg[window],
            ag[window],
            np.exp(-XI * (day - dates[window]).astype(float)),
            teams,
            start_x,
        )
        season = int(seasons[today[0]])
        left = [teams[t] for t in sorted(by_season.get(season - 1, set()) - by_season[season]) if t in teams]
        fallback = (float(f.att[left].mean()), float(f.defence[left].mean())) if left else (0.0, 0.0)
        for i in today:
            att_h, def_h = f.params(home_names[i], fallback)
            att_a, def_a = f.params(away_names[i], fallback)
            lh = float(np.exp(f.mu + f.home + att_h - def_a))
            la = float(np.exp(f.mu + att_a - def_h))
            out.append((ids[i], lh, la, *probabilities(lh, la, f.rho)))
    return out
