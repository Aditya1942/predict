"""render: schema-v1 document -> rich terminal view (spec §11, variant A). Reads only the document.

CONTRACT (other modules build against this; implement behind it):
"""

from rich.console import Console

from predict.schema import Prediction


def render(doc: Prediction, console: Console) -> None:
    raise NotImplementedError


def render_history(docs: list[Prediction], console: Console) -> None:
    """One line per Prediction: made_at, Match, kickoff, Picks."""
    raise NotImplementedError
