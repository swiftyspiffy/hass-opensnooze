"""State, delivery ordering and expiry for one phone or machine."""

from datetime import datetime, timedelta

from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.event import async_call_later
from homeassistant.util import dt as dt_util

from .protocol import MACHINE_TYPES


class Device:
    """Keep each device's observations independent, even on a shared webhook."""

    def __init__(
        self, hass, entry, *, machine_id=None, machine_type=None, number=1, via=None
    ):
        self.hass = hass
        self.machine_id = machine_id
        self.machine_type = machine_type
        self.number = number
        self.identifier = entry.entry_id
        name = entry.title
        model = None
        if machine_id:
            self.identifier += f"_{machine_id}"
            model = MACHINE_TYPES[machine_type]
            name += f" {model}"
            if number > 1:
                name += f" {number}"
        self.info = DeviceInfo(
            identifiers={(entry.domain, self.identifier)},
            name=name,
            manufacturer="OpenSnooze",
            model=model,
            via_device_id=via,
        )
        self.state = {}
        self.replay = None
        self.live = {}
        self.listeners = set()
        self._cancel = {}

    @callback
    def notify(self, kind=None):
        for listener in tuple(self.listeners):
            listener(kind)

    @callback
    def expire(self, key, seconds):
        if cancel := self._cancel.pop(key, None):
            cancel()

        @callback
        def clear(_):
            self._cancel.pop(key, None)
            if key == "live":
                self.live = {}
            elif key == "replay":
                self.replay = None
            else:
                self.state.pop(key, None)
            self.notify()

        if seconds <= 0:
            clear(None)
        else:
            self._cancel[key] = async_call_later(self.hass, seconds, clear)

    @callback
    def close(self):
        for cancel in self._cancel.values():
            cancel()
        self._cancel.clear()

    def restore(self, state):
        self.state = state
        for key in ("therapy", "connected"):
            if key in self.state:
                age = dt_util.utcnow() - datetime.fromisoformat(self.state[key + "_at"])
                self.expire(
                    key, timedelta(hours=16).total_seconds() - age.total_seconds()
                )

    def next_state(self, kind, values, ident, instant, now):
        """Stage an update without exposing it before the store write succeeds."""
        if kind == "live":
            # A first sample creates the device but never persists live values.
            return self.state
        seen = self.state.get("ids", [])
        if ident in seen:
            return None
        new = {
            **self.state,
            "ids": [*seen[-127:], ident],
            "last_update": now.isoformat(),
        }
        if kind == "night_saved":
            previous = self.state.get("night", {})
            if values["date"] < previous.get("date", ""):
                return None
            if values["date"] == previous.get("date"):
                if not previous["partial"] and values["partial"]:
                    return None
                if instant < datetime.fromisoformat(self.state["night_at"]):
                    return None
            new["night"] = values
            new["night_at"] = instant.isoformat()
        else:
            for key, value in values.items():
                if key + "_at" in new and instant < datetime.fromisoformat(
                    new[key + "_at"]
                ):
                    return None
                new[key] = value
                new[key + "_at"] = instant.isoformat()
        return new

    def apply(self, kind, values, state):
        if kind == "live":
            self.live = values
            self.expire("live", 100)
            self.notify()
            return
        self.state = state
        if "therapy" in values:
            self.replay = None
        for key in ("therapy", "connected"):
            if key in values:
                self.expire(key, 16 * 3600)
                if not values[key]:
                    self.expire("live", 0)
        self.notify(kind)
