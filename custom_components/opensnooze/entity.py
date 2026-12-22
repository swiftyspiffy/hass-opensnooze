"""Shared local-push entity behavior."""

from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity

from . import DOMAIN


class OpenSnoozeEntity(Entity):
    _attr_should_poll = False
    _attr_has_entity_name = True

    def __init__(self, entry, key, name):
        self.receiver = entry.runtime_data
        self.key = key
        self._attr_name = name
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer="OpenSnooze",
        )

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.receiver.listeners.add(self.updated)
        self.async_on_remove(lambda: self.receiver.listeners.discard(self.updated))

    @callback
    def updated(self, kind):
        self.async_write_ha_state()
