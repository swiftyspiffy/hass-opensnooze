"""Show a new or existing phone's private address in Home Assistant."""

from urllib.parse import urlsplit

import probatio
from homeassistant import config_entries
from homeassistant.components import webhook
from homeassistant.core import callback
from homeassistant.helpers import selector
from homeassistant.helpers.network import NoURLAvailableError

from . import DOMAIN
from .access import (
    CLOUD_HOOK,
    DEVICES,
    client_address,
    cloud_api,
    cloud_errors,
    is_tailscale,
    known_devices,
    retire_cloud_hook,
)
from .history import ALLOW_REPLAY


def _pairing_form(hass, hook):
    """Use the same local address for the text and Home Assistant's QR renderer."""
    try:
        address = webhook.async_generate_url(
            hass, hook, allow_external=False, prefer_external=False
        )
    except NoURLAvailableError:
        address = "http://homeassistant.local:8123" + webhook.async_generate_path(hook)
    return _qr_form("pair", address)


def _qr_form(step, address):
    return {
        "step_id": step,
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


class OpenSnoozeOptionsFlow(config_entries.OptionsFlowWithReload):
    """Manage a single pairing without changing its local credential."""

    window = None

    @callback
    def async_remove(self):
        if self.window:
            self.window.close()

    @property
    def devices(self):
        return self.config_entry.options.get(DEVICES, {})

    def _save_devices(self, devices):
        options = dict(self.config_entry.options)
        if devices:
            options[DEVICES] = devices
        else:
            options.pop(DEVICES, None)
        return self.async_create_entry(title="", data=options)

    async def async_step_init(self, user_input=None):
        choices = ["pair", "tailscale", "replay"]
        active = cloud_api(self.hass)
        enabled = self.config_entry.options.get(CLOUD_HOOK)
        if active or enabled:
            choices.append("cloud")
        if active and enabled:
            choices.append("cloud_pair")
        return self.async_show_menu(step_id="init", menu_options=choices)

    async def async_step_replay(self, user_input=None):
        options = dict(self.config_entry.options)
        if user_input is not None:
            if user_input["enabled"]:
                options[ALLOW_REPLAY] = True
            else:
                options.pop(ALLOW_REPLAY, None)
            return self.async_create_entry(title="", data=options)
        return self.async_show_form(
            step_id="replay",
            data_schema=probatio.Schema(
                {
                    probatio.Required(
                        "enabled", default=options.get(ALLOW_REPLAY, False)
                    ): bool
                }
            ),
            last_step=True,
        )

    async def async_step_pair(self, user_input=None):
        if user_input is not None:
            return self.async_create_entry(title="", data=self.config_entry.options)
        return self.async_show_form(
            **_pairing_form(self.hass, self.config_entry.data["webhook_id"])
        )

    async def async_step_tailscale(self, user_input=None):
        choices = ["discover"]
        if known_devices(self.hass).keys() - self.devices.keys():
            choices.append("choose")
        if self.devices:
            choices.append("manage")
        choices.append("manual")
        return self.async_show_menu(step_id="tailscale", menu_options=choices)

    async def async_step_discover(self, user_input=None):
        errors = {}
        if self.window is None:
            receiver = getattr(self.config_entry, "runtime_data", None)
            if receiver is None or receiver.closed:
                return self.async_abort(reason="unavailable")
            self.window = receiver.discover()
        if not self.window.active:
            return self.async_abort(reason="expired")
        if user_input is not None:
            if self.window.code is None:
                errors["base"] = "waiting"
            elif self.window.code != user_input["code"].strip():
                errors["code"] = "wrong_code"
            else:
                address = self.window.address
                self.window.close()
                return self._save_devices(
                    {
                        **self.devices,
                        address: user_input["name"].strip() or self.config_entry.title,
                    }
                )
        return self.async_show_form(
            step_id="discover",
            data_schema=probatio.Schema(
                {
                    probatio.Required("code"): str,
                    probatio.Optional("name", default=self.config_entry.title): str,
                }
            ),
            errors=errors,
            last_step=True,
        )

    async def async_step_choose(self, user_input=None):
        devices = known_devices(self.hass)
        if user_input is not None:
            address = user_input["device"]
            if address not in devices or self._choices.get(address) != devices[address]:
                return self.async_abort(reason="unavailable")
            return self._save_devices({**self.devices, address: devices[address]})
        self._choices = {k: v for k, v in devices.items() if k not in self.devices}
        if not self._choices:
            return self.async_abort(reason="unavailable")
        return self.async_show_form(
            step_id="choose",
            data_schema=probatio.Schema(
                {
                    probatio.Required("device"): selector.SelectSelector(
                        {
                            "options": [
                                {"value": ip, "label": f"{name} ({ip})"}
                                for ip, name in self._choices.items()
                            ],
                        }
                    )
                }
            ),
            last_step=True,
        )

    async def async_step_manual(self, user_input=None):
        if user_input is not None:
            address = client_address(user_input["address"].strip())
            if is_tailscale(address):
                return self._save_devices(
                    {
                        **self.devices,
                        str(address): user_input["name"].strip()
                        or self.config_entry.title,
                    }
                )
        return self.async_show_form(
            step_id="manual",
            data_schema=probatio.Schema(
                {
                    probatio.Required("address"): str,
                    probatio.Optional("name", default=self.config_entry.title): str,
                }
            ),
            errors={"address": "invalid_tailscale_ip"}
            if user_input is not None
            else {},
            last_step=True,
        )

    async def async_step_manage(self, user_input=None):
        if user_input is not None:
            remove = set(user_input["remove"])
            return self._save_devices(
                {ip: label for ip, label in self.devices.items() if ip not in remove}
            )
        return self.async_show_form(
            step_id="manage",
            data_schema=probatio.Schema(
                {
                    probatio.Required("remove"): selector.SelectSelector(
                        {
                            "options": [
                                {"value": ip, "label": f"{name} ({ip})"}
                                for ip, name in self.devices.items()
                            ],
                            "multiple": True,
                            "mode": "list",
                        }
                    )
                }
            ),
            last_step=True,
        )

    async def async_step_cloud(self, user_input=None):
        options = dict(self.config_entry.options)
        hook = options.get(CLOUD_HOOK)
        if user_input is not None:
            if user_input["enabled"]:
                if not cloud_api(self.hass):
                    return self.async_abort(reason="cloud_unavailable")
                if not hook:
                    options[CLOUD_HOOK] = webhook.async_generate_id()
            elif hook:
                options.pop(CLOUD_HOOK)
                await retire_cloud_hook(self.hass, hook)
            return self.async_create_entry(title="", data=options)
        return self.async_show_form(
            step_id="cloud",
            data_schema=probatio.Schema(
                {probatio.Required("enabled", default=bool(hook)): bool}
            ),
            last_step=True,
        )

    async def async_step_cloud_pair(self, user_input=None):
        if user_input is not None:
            return self.async_create_entry(title="", data=self.config_entry.options)
        hook = self.config_entry.options.get(CLOUD_HOOK)
        cloud = cloud_api(self.hass)
        if not hook or not cloud or not cloud.async_is_connected(self.hass):
            return self.async_abort(reason="cloud_unavailable")
        try:
            address = await cloud.async_get_or_create_cloudhook(self.hass, hook)
            url = urlsplit(address)
            if (
                url.scheme != "https"
                or url.netloc != "hooks.nabu.casa"
                or len(url.path) <= 1
            ):
                return self.async_abort(reason="cloud_unavailable")
        except cloud_errors(self.hass):
            return self.async_abort(reason="cloud_unavailable")
        return self.async_show_form(**_qr_form("cloud_pair", address))
