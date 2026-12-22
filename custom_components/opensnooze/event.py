"""Use the event entity as a native automation trigger."""

from typing import ClassVar

from homeassistant.components.event import EventEntity
from homeassistant.core import callback

from .entity import OpenSnoozeEntity
from .protocol import KINDS


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([UpdateEvent(entry, "update", "Update")])


class UpdateEvent(OpenSnoozeEntity, EventEntity):
    _attr_event_types: ClassVar[list[str]] = [kind for kind in KINDS if kind != "live"]

    @callback
    def updated(self, kind):
        if kind in self._attr_event_types:
            self._trigger_event(kind)
            self.async_write_ha_state()
