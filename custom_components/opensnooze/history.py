"""Completed therapy intervals, independent of the live delivery clock."""

from datetime import UTC, datetime, timedelta

ALLOW_REPLAY = "allow_replay"
MAX_SESSIONS = 1000


def parse_history(data, now):
    """Require a fresh envelope with an explicit playback choice and past intervals."""
    sessions = data["sessions"]
    if (
        data.get("historical") is not True
        or type(data["replay_live"]) is not bool
        or data.get("simulated")
        or "event_id" not in data
        or data["source"] not in ("machine", "delivery_log")
        or not isinstance(sessions, list)
        or not 1 <= len(sessions) <= 32
    ):
        raise ValueError("history")
    intervals = []
    for session in sessions:
        start = datetime.fromisoformat(session["start"])
        end = datetime.fromisoformat(session["end"])
        if (
            not start.tzinfo
            or not end.tzinfo
            or start >= end
            or end > now
            or (intervals and start < intervals[-1][1])
        ):
            raise ValueError("interval")
        intervals.append((start.astimezone(UTC), end.astimezone(UTC)))
    if end - intervals[0][0] > timedelta(hours=36):
        raise ValueError("span")
    return {
        "intervals": intervals,
        "source": data["source"],
        "live": data["replay_live"],
    }


def merge_history(existing, values, machine_id, ident):
    """Stage the entire night. A replay reserves every included interval once."""
    history = list(existing)
    if values["live"] and any(row.get("replay_id") == ident for row in history):
        return None
    for start, end in values["intervals"]:
        row = {
            "start": start.isoformat(),
            "end": end.isoformat(),
            "source": values["source"],
            "machine_id": machine_id,
        }
        for index, old in enumerate(history):
            same = old["machine_id"] == machine_id and old["start"] == row["start"]
            # A machine report can refine times recovered from webhook arrivals.
            recovered = (
                old["source"] != row["source"]
                and old["machine_id"] in (None, machine_id)
                and abs(datetime.fromisoformat(old["start"]) - start)
                <= timedelta(minutes=2)
                and abs(datetime.fromisoformat(old["end"]) - end)
                <= timedelta(minutes=2)
            )
            if not same and not recovered:
                continue
            if "replay_id" in old and values["live"]:
                return None
            if old["source"] == "machine" and row["source"] == "delivery_log":
                row = old.copy()
            if "replay_id" in old:
                row["replay_id"] = old["replay_id"]
            history.pop(index)
            break
        if values["live"]:
            row["replay_id"] = ident
        history.append(row)
    # Evict by insertion order, so even an old night can be imported safely.
    return history[-MAX_SESSIONS:]
