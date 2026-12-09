from types import SimpleNamespace

import pytest

from predict.claude import ClaudeFailed, ClaudeResult, FakeClaude, _parse, inline_refs


def test_fake_answers_in_order_and_records_calls():
    fake = FakeClaude([ClaudeResult("a"), ClaudeFailed("boom")])
    assert fake.run("p1", tools=["WebSearch"]).text == "a"
    with pytest.raises(ClaudeFailed):
        fake.run("p2")
    assert [c["prompt"] for c in fake.calls] == ["p1", "p2"]
    assert fake.calls[0]["tools"] == ["WebSearch"]


def _result(**kw):
    base = dict(is_error=False, subtype="success", result="done", structured_output=None, errors=None)
    return SimpleNamespace(**(base | kw))


def test_parse_text_and_structured():
    assert _parse(_result(), structured=False) == ClaudeResult("done")
    assert _parse(_result(structured_output='{"a": 1}'), structured=True).structured == {"a": 1}


@pytest.mark.parametrize(
    "result",
    [None, _result(is_error=True, subtype="error_max_turns"), _result(structured_output=None)],
)
def test_parse_failures(result):
    with pytest.raises(ClaudeFailed):
        _parse(result, structured=True)


def test_inline_refs():
    schema = {"$defs": {"X": {"type": "integer"}}, "properties": {"x": {"$ref": "#/$defs/X"}}}
    assert inline_refs(schema) == {"properties": {"x": {"type": "integer"}}}
