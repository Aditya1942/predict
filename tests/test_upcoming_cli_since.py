from datetime import UTC, datetime, timedelta

from predict.upcoming_cli import default_since


def test_default_since_keeps_tonights_and_in_play_kickoffs():
    now = datetime(2026, 12, 9, 18, 31, tzinfo=UTC)
    since = default_since(now)
    assert since <= datetime(2026, 12, 9, 17, 45, tzinfo=UTC)  # kicked off 46 min ago: maybe in play
    assert since > now - timedelta(hours=4)
