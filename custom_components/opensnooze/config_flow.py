"""Show a new or existing phone's private address in Home Assistant."""

import probatio
from homeassistant import config_entries
from homeassistant.components import webhook
from homeassistant.core import callback
from homeassistant.helpers import selector
from homeassistant.helpers.network import NoURLAvailableError

from . import DOMAIN


def _pairing_form(hass, hook):
    """Use the same local address for the text and Home Assistant's QR renderer."""
    try:
        address = webhook.async_generate_url(
            hass, hook, allow_external=False, prefer_external=False
        )
    except NoURLAvailableError:
        address = "http://homeassistant.local:8123" + webhook.async_generate_path(hook)
    return {
        "step_id": "pair",
        "description_placeholders": {"address": address},
        "data_schema": probatio.Schema(
            {
                probatio.Optional("qr_code"): selector.QrCodeSelector(
                    selector.QrCodeSelectorConfig(data=address, scale=5)
                )
            }
        ),
        "last_step": True,
    }


class OpenSnoozeFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """One entry per sender. The webhook secret is never an entity ID."""

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return OpenSnoozeOptionsFlow()

    async def async_step_user(self, user_input=None):
        if user_input is None or not user_input["name"].strip():
            return self.async_show_form(
                step_id="user",
                data_schema=probatio.Schema(
                    {probatio.Required("name", default="OpenSnooze"): str}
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
        return self.async_show_form(**_pairing_form(self.hass, self._hook))


class OpenSnoozeOptionsFlow(config_entries.OptionsFlow):
    """Reveal the current address only after an explicit menu choice."""

    async def async_step_init(self, user_input=None):
        return self.async_show_menu(step_id="init", menu_options=["pair"])

    async def async_step_pair(self, user_input=None):
        if user_input is not None:
            # The QR selector is display-only. Never store submitted form values.
            return self.async_create_entry(title="", data=self.config_entry.options)
        return self.async_show_form(
            **_pairing_form(self.hass, self.config_entry.data["webhook_id"])
        )
