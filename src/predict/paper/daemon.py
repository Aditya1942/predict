"""daemon: the loop that runs paper betting unattended (spec decision 15), and its composition root.

Every tick: due Time Points from `schedule.due_jobs` → the engine; late ones → Missed. Settlement every
SETTLE_EVERY; the upcoming sync once a day at SYNC_HOUR UTC. Matches with a provisional kick-off time are left out
until a sync gives the real time (their Time Points would fire at the wrong moment).
"""

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta

from predict.paper.engine import Engine
from predict.paper.schedule import Job, ScheduledMatch, due_jobs
from predict.paper.store import PaperStore, match_key
from predict.paper.strategy import PRE_MATCH, TimePoint
from predict.upcoming import UpcomingStore

log = logging.getLogger(__name__)

TICK = 60  # seconds
SETTLE_EVERY = timedelta(minutes=30)
SYNC_HOUR = 5  # UTC
LOOK_BACK = timedelta(hours=3)  # in-play Time Points of Matches already kicked off
LOOK_AHEAD = timedelta(hours=25)  # T-24h of tomorrow's Matches


@dataclass
class Daemon:
    engine: Engine
    store: PaperStore
    upcoming: UpcomingStore
    sync: Callable[[], object]
    now: Callable[[], datetime] = field(default=lambda: datetime.now(UTC))
    attempts: dict[tuple[str, TimePoint], datetime] = field(default_factory=dict)
    last_settle: datetime | None = None
    last_sync_day: date | None = None

    def matches(self, now: datetime) -> list[ScheduledMatch]:
        out = []
        for m in self.upcoming.list(since=now - LOOK_BACK, until=now + LOOK_AHEAD):
            if m.home is None or m.away is None or m.kickoff_provisional:
                continue
            key = match_key(m.competition, m.home, m.away, m.kickoff)
            out.append(ScheduledMatch(key, m.competition, m.home, m.away, m.kickoff))
        return out

    def tick(self) -> None:
        now = self.now()
        if now.hour >= SYNC_HOUR and self.last_sync_day != now.date():
            self._safe("sync", self.sync)
            self.last_sync_day = now.date()
        matches = self.matches(now)
        jobs = due_jobs(matches, now, done=self.store.done(), attempts=self.attempts)
        in_play: list[Job] = []
        for job in jobs:
            if job.late:
                self._safe("late", lambda job=job: self.engine.late(job))
            elif job.time_point.in_play:
                in_play.append(job)
            else:
                self._safe("pre-match", lambda job=job: self.engine.run_pre_match(job.match, job.time_point))
        if in_play:
            outcomes = self._safe("in-play", lambda: self.engine.run_in_play(in_play)) or {}
            for key, outcome in outcomes.items():
                if outcome == "retry":
                    self.attempts[key] = now
                else:
                    self.attempts.pop(key, None)
        self._accumulators(matches)
        if self.last_settle is None or now - self.last_settle >= SETTLE_EVERY:
            self._safe("settle", self.engine.settle)
            self.last_settle = now

    def _accumulators(self, matches: list[ScheduledMatch]) -> None:
        """Once every Match of a day is done with a pre-match Time Point, place that day's Accumulators (the store
        ignores a second placement, so repeating this is harmless)."""
        done = self.store.done()
        by_day: dict[date, list[ScheduledMatch]] = {}
        for m in matches:
            by_day.setdefault(m.kickoff.date(), []).append(m)
        for day, day_matches in by_day.items():
            for tp in PRE_MATCH:
                if all((m.key, tp) in done for m in day_matches):
                    self._safe("accumulators", lambda day=day, tp=tp: self.engine.place_accumulators(day, tp))

    def run_forever(self) -> None:
        log.info("paper daemon started")
        while True:
            self._safe("tick", self.tick)
            time.sleep(TICK)

    def _safe(self, what: str, fn: Callable[[], object]) -> object:
        try:
            return fn()
        except Exception:  # noqa: BLE001 - one failing job never stops the daemon
            log.exception("paper %s failed", what)
            return None


# --- composition root ---


def build_daemon() -> Daemon:
    import httpx

    from predict.config import PREDICT_HOME, load_settings
    from predict.find import COMPETITIONS
    from predict.http import CachedHttp
    from predict.names import Aliases
    from predict.paper.budget import Budget
    from predict.paper.model import ModelDeps
    from predict.paper.odds import ApiFootball
    from predict.paper.strategy import all_strategies
    from predict.prediction import build, run_prediction
    from predict.upcoming_cli import default_since, run_sync

    settings = load_settings()
    if not settings.api_football_key:
        from predict.errors import Stop

        raise Stop("paper betting needs API_FOOTBALL_KEY (free at api-football.com) in ~/.predict/.env")
    clock = lambda: datetime.now(UTC)  # noqa: E731
    store = PaperStore(PREDICT_HOME / "paper.db")
    upcoming = UpcomingStore(PREDICT_HOME / "upcoming.db")
    client = httpx.Client(timeout=30, follow_redirects=True)
    http = CachedHttp(client, db_path=settings.cache_dir / "http.db", now=clock)
    budget = Budget(PREDICT_HOME / "paper.db", now=clock)
    odds = ApiFootball(http, settings.api_football_key, Aliases.load(), budget, clock)

    # `build` fixes its clock for one run, so each model call builds fresh
    def find_match(text: str, now: datetime, day: date | None):
        return build(settings, now, budget=budget).steps.find_match(text, now, day, None)

    def team_strengths(match, now: datetime):
        return build(settings, now, budget=budget).steps.team_strengths(match, now)

    def full_prediction(text: str, now: datetime, day: date):
        return run_prediction(build(settings, now, budget=budget).steps, text, now, day)

    engine = Engine(
        store=store,
        odds=odds,
        model=ModelDeps(find_match=find_match, team_strengths=team_strengths, full_prediction=full_prediction),
        strategies={s.id: s for s in all_strategies()},
        now=clock,
    )

    def sync() -> object:
        now = clock()
        return run_sync(upcoming, settings, default_since(now), now, list(COMPETITIONS))

    return Daemon(engine=engine, store=store, upcoming=upcoming, sync=sync, now=clock)
