"""The local web app's backend (docs/specs/2026-12-09-web-app.md): a FastAPI app over `run_prediction`,
`History` and `UpcomingStore`. Started by `predict serve`."""

from predict.web.app import Services, create_app, real_services

__all__ = ["Services", "create_app", "real_services"]
