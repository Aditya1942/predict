import json
from pathlib import Path

import pytest

from predict.claude import ClaudeFailed, ClaudeResult, FakeClaude
from predict.conclusion import conclusion
from predict.schema import Prediction

SAMPLE = Path(__file__).parent / "fixtures" / "prediction-v1.json"


@pytest.fixture
def doc() -> Prediction:
    return Prediction.model_validate_json(SAMPLE.read_text())


def test_returns_claude_text_stripped(doc):
    claude = FakeClaude([ClaudeResult(text="  Arsenal edge it.\n")])
    assert conclusion(doc, claude=claude) == "Arsenal edge it."


def test_one_text_run_without_tools(doc):
    claude = FakeClaude([ClaudeResult(text="ok")])
    conclusion(doc, claude=claude)
    (call,) = claude.calls
    assert call["tools"] == []
    assert call["output_schema"] is None


def test_prompt_carries_document_with_conclusion_cleared(doc):
    claude = FakeClaude([ClaudeResult(text="ok")])
    conclusion(doc, claude=claude)
    prompt = claude.calls[0]["prompt"]
    assert doc.conclusion not in prompt
    start, end = prompt.index("<prediction>") + len("<prediction>"), prompt.index("</prediction>")
    sent = json.loads(prompt[start:end])
    assert sent["conclusion"] is None
    assert sent["match"]["home"] == "Arsenal FC"
    assert sent["markets"] == json.loads(doc.model_dump_json())["markets"]


def test_prompt_restates_our_percentages_and_forbids_others(doc):
    claude = FakeClaude([ClaudeResult(text="ok")])
    conclusion(doc, claude=claude)
    prompt = claude.calls[0]["prompt"]
    assert "Match Result: Arsenal FC 47% / Draw 26% / Real Madrid CF 27%" in prompt
    assert "Total Goals 1.5: Over 76% / Under 24%" in prompt
    assert "Total Goals 2.5: Over 52% / Under 48%" in prompt
    assert "Never state a percentage different from ours" in prompt


def test_prompt_asks_for_each_section(doc):
    claude = FakeClaude([ClaudeResult(text="ok")])
    conclusion(doc, claude=claude)
    prompt = claude.calls[0]["prompt"].lower()
    for needle in ("second opinion", "team news", "key stats", "pick", "tie"):
        assert needle in prompt


def test_empty_answer_fails(doc):
    with pytest.raises(ClaudeFailed):
        conclusion(doc, claude=FakeClaude([ClaudeResult(text="   ")]))


def test_claude_failure_propagates(doc):
    with pytest.raises(ClaudeFailed, match="boom"):
        conclusion(doc, claude=FakeClaude([ClaudeFailed("boom")]))
