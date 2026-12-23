"""One read-only calendar per pairing. Historical sessions are never upcoming."""

from datetime import datetime

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.core import callback

from .entity import OpenSnoozeEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities(
        [TherapyHistory(entry.runtime_data.phone, "therapy_history", "Therapy history")]
    )


class TherapyHistory(OpenSnoozeEntity, CalendarEntity):
    @property
    def event(self):
        return None

    @callback
    def updated(self, kind):
        if kind == "session_history":
            self.async_update_event_listeners()

    async def async_get_events(self, hass, start_date, end_date):
        events = []
        for row in self.device.state.get("history", []):
            start = datetime.fromisoformat(row["start"])
            end = datetime.fromisoformat(row["end"])
            if start >= end_date or end <= start_date:
                continue
            description = (
                "Approximate times recovered from delivery logs."
                if row["source"] == "delivery_log"
                else "Times from a saved OpenSnooze report."
            )
            events.append(
                CalendarEvent(
                    start=start,
                    end=end,
                    summary="Therapy session",
                    description=description,
                )
            )
        return sorted(events, key=lambda event: event.start)
