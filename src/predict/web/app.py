"""FastAPI app: the API table of docs/specs/2026-12-09-web-app.md, plus `web/dist` when it is built.

`create_app(services)` takes its dependencies bound (`Services`); `real_services()` wires the real ones, tests
bind fakes. The API never prompts: an ambiguous team ends a job with an `error` event naming the candidates.
"""

import asyncio
import logging
import threading
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime, time, timedelta
from datetime import date as Date
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response, StreamingResponse
from pydantic import BaseModel, Field

from predict import goals
from predict.errors import Stop
from predict.find import COMPETITIONS, AmbiguousTeam
from predict.history import History
from predict.paper.store import PaperStore
from predict.prediction import Steps, run_prediction
from predict.schema import MatchResultMarket, Prediction, TotalGoalsMarket
from predict.upcoming import SyncReport, UpcomingMatch, UpcomingStore
from predict.web.jobs import Job, Jobs, sse

log = logging.getLogger(__name__)

DEV_ORIGINS = ["http://localhost:5173"]  # the Vite dev server
DIST = Path(__file__).resolve().parents[3] / "web" / "dist"
DEFAULT_RHO = 0.0  # v1 documents with no cached fit for their Competition: plain independent Poisson
MATCH_DAYS = 7  # /api/matches default window: from .. from + 7 days

CODE_OF_SLUG = {slug: code for code, (slug, _) in COMPETITIONS.items()}


@dataclass(frozen=True)
class Services:
    history: History
    upcoming: UpcomingStore
    steps: Callable[[bool], Steps]  # fresh -> Steps for one run (built in the job's thread)
    sync: Callable[[], list[SyncReport]]  # the upcoming sync; may raise Stop
    rho: Callable[[str], float | None]  # Competition code -> cached ρ, for v1 documents' Scoreline Probabilities
    now: Callable[[], datetime] = field(default=lambda: datetime.now(UTC))
    paper: PaperStore | None = None  # paper betting; None = no /api/paper routes


def real_services() -> Services:
    from predict.config import PREDICT_HOME, load_settings
    from predict.prediction import build
    from predict.stats import cached_rho
    from predict.upcoming_cli import default_since, run_sync

    upcoming = UpcomingStore(PREDICT_HOME / "upcoming.db")

    def sync() -> list[SyncReport]:
        settings = load_settings()
        now = datetime.now(UTC)
        return run_sync(upcoming, settings, default_since(now), now, list(COMPETITIONS))

    return Services(
        history=History(PREDICT_HOME / "history.db"),
        upcoming=upcoming,
        steps=lambda fresh: build(load_settings(), datetime.now(UTC), fresh=fresh).steps,
        sync=sync,
        rho=lambda code: cached_rho(PREDICT_HOME / "cache", code),
        paper=PaperStore(PREDICT_HOME / "paper.db"),
    )


class PredictRequest(BaseModel):
    home: str = Field(min_length=1)
    away: str = Field(min_length=1)
    date: Date | None = None  # kickoff date (UTC)
    no_news: bool = False
    fresh: bool = False


def create_app(services: Services, *, dist: Path | None = DIST) -> FastAPI:
    app = FastAPI(title="predict", docs_url="/api/docs", openapi_url="/api/openapi.json")
    app.add_middleware(CORSMiddleware, allow_origins=DEV_ORIGINS, allow_methods=["*"], allow_headers=["*"])
    jobs = Jobs()
    if services.paper is not None:
        from predict.web.paper_api import paper_router

        app.include_router(paper_router(services.paper))

    # --- matches ---

    @app.get("/api/matches")
    def matches(
        from_: Annotated[Date | None, Query(alias="from")] = None,
        to: Date | None = None,
        competition: str | None = None,
    ) -> list[dict[str, Any]]:
        first = from_ or services.now().date()
        last = to or first + timedelta(days=MATCH_DAYS)
        rows = services.upcoming.list(
            since=datetime.combine(first, time(), UTC),
            until=datetime.combine(last + timedelta(days=1), time(), UTC),
            competition=_code(competition),
        )
        runs = services.history.match_runs(first, last)
        latest: dict[int, dict[str, Any] | None] = {}
        out = []
        for m in rows:
            latest_id, count = runs.get((m.home, m.away, m.kickoff.date()), (None, 0))
            if latest_id is not None and latest_id not in latest:
                doc = services.history.get(latest_id)
                latest[latest_id] = None if doc is None else _latest(doc)
            out.append(_upcoming(m) | {"latest_prediction": latest.get(latest_id), "runs": count})
        return out

    @app.post("/api/matches/sync")
    def sync_matches() -> list[dict[str, Any]]:
        try:
            reports = services.sync()
        except Stop as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        return [asdict(r) | {"unmapped": list(r.unmapped)} for r in reports]

    # --- prediction jobs ---

    @app.post("/api/predictions")
    async def start_prediction(body: PredictRequest) -> dict[str, str]:
        job = jobs.create(asyncio.get_running_loop())
        threading.Thread(target=_run_job, args=(job, services, body), daemon=True, name=f"job-{job.id}").start()
        return {"job_id": job.id}

    @app.get("/api/jobs/{job_id}/events")
    async def job_events(job_id: str, request: Request) -> StreamingResponse:
        job = jobs.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail=f"no job {job_id}")

        async def body():
            async for event in job.stream():
                if await request.is_disconnected():
                    return
                yield sse(event)

        return StreamingResponse(
            body(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
        )

    # --- history ---

    @app.get("/api/predictions")
    def predictions(
        team: str | None = None,
        competition: str | None = None,
        limit: Annotated[int, Query(ge=1, le=500)] = 50,
        offset: Annotated[int, Query(ge=0)] = 0,
        sort: Literal["made_at", "kickoff"] = "made_at",
    ) -> dict[str, Any]:
        slug = _slug(competition)
        docs = services.history.list(team=team, limit=limit, competition=slug, offset=offset, order=sort)
        return {
            "items": [_summary(d) for d in docs],
            "total": services.history.count(team=team, competition=slug),
        }

    @app.get("/api/predictions/{prediction_id}")
    def prediction(prediction_id: int) -> Response:
        doc = services.history.get(prediction_id)
        if doc is None:
            raise HTTPException(status_code=404, detail=f"no Prediction #{prediction_id}")
        if doc.scorelines is None:
            rho = services.rho(CODE_OF_SLUG.get(doc.match.competition, ""))
            doc = goals.with_scorelines(doc, DEFAULT_RHO if rho is None else rho)
        return Response(doc.model_dump_json(), media_type="application/json")

    @app.get("/api/teams/{name}/predictions")
    def team_predictions(name: str) -> list[dict[str, Any]]:
        return [_summary(d) for d in services.history.list(team=name, limit=None)]

    @app.get("/api/competitions")
    def competitions() -> list[dict[str, str]]:
        return [{"code": code, "name": name} for code, (_, name) in COMPETITIONS.items()]

    @app.api_route("/api/{rest:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"], include_in_schema=False)
    def api_not_found(rest: str) -> None:
        raise HTTPException(status_code=404, detail=f"no API route /api/{rest}")

    if dist is not None and (dist / "index.html").is_file():
        _mount_spa(app, dist.resolve())
    return app


# --- jobs ---


def _run_job(job: Job, services: Services, body: PredictRequest) -> None:
    def on_step(name: str) -> None:
        if name != "saved":  # sent below, with the id
            job.publish({"step": name})

    try:
        doc = run_prediction(
            services.steps(body.fresh),
            f"{body.home} v {body.away}",
            services.now(),
            body.date,
            no_news=body.no_news,
            choose=None,  # never prompt: an ambiguous name raises AmbiguousTeam
            on_step=on_step,
        )
    except AmbiguousTeam as exc:
        job.publish({"step": "error", "message": str(exc), "candidates": [t.name for t in exc.candidates]})
    except Stop as exc:
        job.publish({"step": "error", "message": str(exc)})
    except Exception as exc:  # noqa: BLE001 - a job must always end with an event
        log.exception("prediction job %s failed", job.id)
        job.publish({"step": "error", "message": f"unexpected error: {exc}"})
    else:
        job.publish({"step": "saved", "prediction_id": doc.id})


# --- shapes ---


def _code(competition: str | None) -> str | None:
    """A football-data.org code from a code or a document slug."""
    if competition is None:
        return None
    return CODE_OF_SLUG.get(competition, competition)


def _slug(competition: str | None) -> str | None:
    """A document slug from a code or a slug."""
    if competition is None:
        return None
    return COMPETITIONS[competition][0] if competition in COMPETITIONS else competition


def _upcoming(m: UpcomingMatch) -> dict[str, Any]:
    return asdict(m) | {"kickoff": m.kickoff.isoformat()}


def _markets(doc: Prediction) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for m in doc.markets:
        if isinstance(m, MatchResultMarket):
            out["match_result"] = m.probabilities.model_dump() | {"pick": m.pick}
        elif isinstance(m, TotalGoalsMarket):
            out[f"total_goals_{str(m.line).replace('.', '_')}"] = m.probabilities.model_dump() | {"pick": m.pick}
    return out


def _latest(doc: Prediction) -> dict[str, Any]:
    markets = _markets(doc)
    return {
        "id": doc.id,
        "made_at": doc.made_at.isoformat(),
        "picks": {k: v["pick"] for k, v in markets.items()},
        "markets": markets,
    }


def _summary(doc: Prediction) -> dict[str, Any]:
    m = doc.match
    return {
        "id": doc.id,
        "made_at": doc.made_at.isoformat(),
        "competition": CODE_OF_SLUG.get(m.competition, m.competition),
        "competition_name": m.competition_name,
        "home": m.home,
        "away": m.away,
        "kickoff": m.kickoff.isoformat(),
        **_markets(doc),
        "projected_goals": doc.projected_goals.final.model_dump(),
        "warnings_count": len(doc.warnings),
    }


# --- static frontend ---


def _mount_spa(app: FastAPI, dist: Path) -> None:
    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str) -> FileResponse:
        target = (dist / path).resolve()
        if path and target.is_file() and target.is_relative_to(dist):
            return FileResponse(target)
        return FileResponse(dist / "index.html")
