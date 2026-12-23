"""OpenSnooze v1. No arbitrary payloads are passed to the event bus or recorder."""

import math
import re
from datetime import date, datetime, timedelta
from uuid import UUID

from .history import parse_history

MACHINE_TYPES = {
    "airsense_11": "AirSense 11",
    "airmini": "AirMini",
    "transcend_micro": "Transcend Micro",
    "hms_cpap": "HMS-CPAP",
    "other": "CPAP",
}
NIGHT = {
    "usage_minutes": ("Usage", "min"),
    "ahi": ("AHI", "events/h"),
    "leak_l_min": ("Leak", "L/min"),
    "total_leak_l_min": ("Total leak", "L/min"),
    "score": ("Score", None),
    "mask_count": ("Mask on/off", None),
}
LIVE = {
    "pressure_cm_h2o": ("Mask pressure", "cmH₂O"),
    "live_leak_l_min": ("Current leak", "L/min"),
    "respiratory_rate": ("Respiratory rate", "breaths/min"),
    "tidal_volume_ml": ("Tidal volume", "mL"),
    "minute_ventilation_l_min": ("Minute ventilation", "L/min"),
}
KINDS = (
    "test",
    "night_saved",
    "session_started",
    "session_ended",
    "connection",
    "live",
)


def parse_machine(data: dict) -> tuple[str | None, str | None]:
    """Only real events with a complete, opaque identity can create devices."""
    if type(data.get("simulated", False)) is not bool:
        raise ValueError("simulated")
    if data["event_type"] == "test" or data.get("simulated"):
        return None, None
    if "machine_id" not in data and "machine_type" not in data:
        return None, None
    identifier = data.get("machine_id")
    model = data.get("machine_type")
    if not isinstance(identifier, str) or not re.fullmatch(
        r"[0-9a-fA-F]{32}|[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}",
        identifier,
    ):
        raise ValueError("machine_id")
    if not isinstance(model, str) or model not in MACHINE_TYPES:
        raise ValueError("machine_type")
    return identifier.replace("-", "").lower(), model


def parse(data: dict, now: datetime) -> tuple[str, dict, str, datetime]:
    """Validate and normalize one message before changing state."""
    if (
        not isinstance(data, dict)
        or type(data.get("version")) is not int
        or data["version"] != 1
    ):
        raise ValueError("version")
    kind = data["event_type"]
    if kind not in KINDS and kind != "session_history":
        raise ValueError("event_type")
    instant = datetime.fromisoformat(data["time"])
    if not instant.tzinfo or instant - now > timedelta(minutes=2):
        raise ValueError("time")
    if kind != "night_saved" and now - instant > timedelta(seconds=120):
        raise ValueError("stale")
    ident = (
        str(UUID(data["event_id"]))
        if "event_id" in data
        else f"{kind}/{instant.isoformat()}"
    )
    if kind == "session_history":
        return kind, parse_history(data, now), ident, instant
    if "replay_live" in data or data.get("historical"):
        raise ValueError("history")
    values = {}
    if kind == "night_saved":
        values["date"] = date.fromisoformat(data["date"]).isoformat()
        if type(data["partial"]) is not bool:
            raise ValueError("partial")
        values["partial"] = data["partial"]
        if "leak_l_min" in data and "total_leak_l_min" in data:
            raise ValueError("leak")
    if kind in ("night_saved", "live"):
        fields = NIGHT if kind == "night_saved" else LIVE
        if not fields.keys() & data.keys():
            raise ValueError("no readings")
        for key in fields.keys() & data.keys():
            value = data[key]
            if (
                type(value) not in (int, float)
                or not math.isfinite(value)
                or not 0 <= value < 1e6
            ):
                raise ValueError(key)
            if (
                key in ("score", "usage_minutes", "mask_count")
                and type(value) is not int
            ):
                raise ValueError(key)
            if (
                key == "score"
                and value > 100
                or key == "usage_minutes"
                and value > 1500
            ):
                raise ValueError(key)
            values[key] = value
    if kind == "connection":
        if type(data["connected"]) is not bool:
            raise ValueError("connected")
        values["connected"] = data["connected"]
    if kind.startswith("session_"):
        values["therapy"] = kind == "session_started"
    return kind, values, ident, instant
