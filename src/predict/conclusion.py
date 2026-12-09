"""conclusion: the finished document -> Claude-written text (spec §10). Never a different % from ours.

CONTRACT (other modules build against this; implement behind it):
"""

from predict.claude import ClaudeFailed, ClaudeRunner
from predict.schema import MatchResultMarket, Prediction

_PROMPT = """\
You write the Conclusion for one football Prediction. The full Prediction document is below as JSON
(its "conclusion" field is empty: that is what you write).

<prediction>{document}</prediction>

Our probabilities, which come from our stats model and are final:
{ours}

Write a short Conclusion (one or two short paragraphs, plain text, no headings, no Markdown) that covers:
- The three Markets: Match Result, Total Goals 1.5 and Total Goals 2.5.
- Where we agree or disagree with the Second Opinion (API-Football); if it was skipped, say so briefly.
- The Team News that matters, and the key stats (Team Strength, xG, League Strength when present).
- Tie context when it applies (e.g. a Champions League Match, or the score and minute if the Match is in play).
- A Pick per Market, matching the "pick" in our markets.

Rules:
- Never state a percentage different from ours. Use only the percentages listed above, or none at all.
- Do not invent facts that are not in the document. Do not search the web.
- Answer with the Conclusion text only.
"""


def conclusion(doc: Prediction, *, claude: ClaudeRunner) -> str:
    """Raises claude.ClaudeFailed; the orchestrator turns that into `conclusion: null` + a warning."""
    document = doc.model_copy(update={"conclusion": None}).model_dump_json()
    result = claude.run(_PROMPT.format(document=document, ours=_ours(doc)))
    text = result.text.strip()
    if not text:
        raise ClaudeFailed("Claude run failed: the Conclusion came back empty")
    return text


def _pct(p: float) -> str:
    return f"{p * 100:.0f}%"


def _ours(doc: Prediction) -> str:
    lines = []
    for m in doc.markets:
        if isinstance(m, MatchResultMarket):
            p = m.probabilities
            lines.append(
                f"- Match Result: {doc.match.home} {_pct(p.home)} / Draw {_pct(p.draw)} / "
                f"{doc.match.away} {_pct(p.away)} (pick: {m.pick})"
            )
        else:
            p = m.probabilities
            lines.append(f"- Total Goals {m.line}: Over {_pct(p.over)} / Under {_pct(p.under)} (pick: {m.pick})")
    return "\n".join(lines)
