"""Contract and privacy checks for the OpenSnooze v1 receiver."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest

from custom_components.opensnooze.protocol import parse

NOW = datetime.now(UTC)
BASE = {
    "version": 1,
    "time": NOW.isoformat(),
    "event_type": "night_saved",
    "date": "2026-12-01",
    "usage_minutes": 400,
    "partial": False,
}


@pytest.mark.parametrize(
    "bad",
    [
        {"version": True},
        {"partial": 1},
        {"usage_minutes": 1501},
        {"mask_count": -1},
        {"event_id": "anything"},
        {"ahi": float("nan")},
        {"score": 101},
        {"time": "2026-11-30"},
        {"date": "2026-02-31"},
        {"event_type": "other"},
        {"leak_l_min": 0, "total_leak_l_min": 11},
    ],
)
def test_invalid(bad):
    with pytest.raises(ValueError):
        parse({**BASE, **bad}, NOW)


def test_allow_list_and_retry_id():
    identifier = str(uuid4())
    kind, values, token, instant = parse(
        {**BASE, "event_id": identifier, "name": "private", "ahi": 0}, NOW
    )
    assert (kind, token) == ("night_saved", identifier)
    assert instant == NOW
    assert values == {
        "date": BASE["date"],
        "partial": False,
        "usage_minutes": 400,
        "ahi": 0,
    }
    for event in ("session_started", "session_ended", "test"):
        assert "usage_minutes" not in parse({**BASE, "event_type": event}, NOW)[1]
