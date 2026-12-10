"""Opt-in smoke test: one real Prediction against the real services. Run with `uv run pytest -m live`.

Needs ~/.predict/.env (FOOTBALL_DATA_ORG_TOKEN; API_FOOTBALL_KEY optional), the Claude login, and optionally Kev
(scripts/kev-serve.sh; Claude scores Team News without it). Nothing is saved to the Prediction History.
"""

import dataclasses
from datetime import UTC, datetime

import pytest

from predict.config import Settings
from predict.prediction import build, run_prediction
from predict.schema import Prediction

TEAM = "Arsenal"


@pytest.mark.live
def test_one_real_prediction():
    now = datetime.now(UTC)
    app = build(Settings(), now)
    steps = dataclasses.replace(app.steps, save=lambda doc: doc)
    doc = run_prediction(steps, TEAM, now)
    Prediction.model_validate_json(doc.model_dump_json())
    result = doc.markets[0].probabilities
    assert result.home + result.draw + result.away == pytest.approx(1.0)
    assert "Arsenal FC" in (doc.match.home, doc.match.away)
    print(doc.model_dump_json(indent=2))
