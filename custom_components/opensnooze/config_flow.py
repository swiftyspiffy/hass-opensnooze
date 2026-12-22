"""Pair a phone by showing a fresh local webhook in the setup dialog."""

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.components import webhook
from homeassistant.helpers.network import NoURLAvailableError

from . import DOMAIN


class OpenSnoozeFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """One entry per sender. The webhook secret is never an entity ID."""

    async def async_step_user(self, user_input=None):
        if user_input is None or not user_input["name"].strip():
            return self.async_show_form(
                step_id="user",
                data_schema=vol.Schema(
                    {vol.Required("name", default="OpenSnooze"): str}
                ),
                errors={"name": "required"} if user_input is not None else {},
            )
        self._name = user_input["name"].strip()
        self._hook = webhook.async_generate_id()
        return await self.async_step_pair()

    async def async_step_pair(self, user_input=None):
        if user_input is not None:
            return self.async_create_entry(
                title=self._name, data={"webhook_id": self._hook}
            )
        try:
            address = webhook.async_generate_url(
                self.hass, self._hook, allow_external=False, prefer_external=False
            )
        except NoURLAvailableError:
            address = "http://homeassistant.local:8123" + webhook.async_generate_path(
                self._hook
            )
        return self.async_show_form(
            step_id="pair",
            data_schema=vol.Schema({}),
            description_placeholders={"address": address},
        )
