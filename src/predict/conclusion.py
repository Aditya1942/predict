"""conclusion: the finished document -> Claude-written text (spec §10). Never a different % from ours.

CONTRACT (other modules build against this; implement behind it):
"""

from predict.claude import ClaudeRunner
from predict.schema import Prediction


def conclusion(doc: Prediction, *, claude: ClaudeRunner) -> str:
    """Raises claude.ClaudeFailed; the orchestrator turns that into `conclusion: null` + a warning."""
    raise NotImplementedError
