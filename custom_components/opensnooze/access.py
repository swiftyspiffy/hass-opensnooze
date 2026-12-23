"""Network choices for a single OpenSnooze pairing."""

import secrets
from ipaddress import IPv4Network, IPv6Network, ip_address

from aiohttp import ClientError
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

DEVICES = "tailscale_devices"
CLOUD_HOOK = "cloud_hook"
TAILSCALE_V4 = IPv4Network("100.64.0.0/10")
TAILSCALE_V6 = IPv6Network("fd7a:115c:a1e0::/48")
PAIRING_SECONDS = 180


def client_address(value):
    if not isinstance(value, str) or "%" in value:
        return None
    try:
        address = ip_address(value)
    except ValueError:
        return None
    if address.version == 6 and address.ipv4_mapped:
        return address.ipv4_mapped
    return address


def is_tailscale(address):
    return address is not None and (address in TAILSCALE_V4 or address in TAILSCALE_V6)


def known_devices(hass):
    """Use only active IP sensors supplied by the optional Tailscale integration."""
    devices = dr.async_get(hass)
    result = {}
    for entity in er.async_get(hass).entities.values():
        if (
            entity.platform != "tailscale"
            or entity.translation_key != "ip"
            or entity.disabled
        ):
            continue
        if not entity.device_id or not (device := devices.async_get(entity.device_id)):
            continue
        if (state := hass.states.get(entity.entity_id)) and is_tailscale(
            address := client_address(state.state)
        ):
            result[str(address)] = device.name_by_user or device.name or "Tailscale"
    return result


class PairingWindow:
    """Only a connection check can propose one client. Approval happens in HA."""

    def __init__(self, hass, on_close):
        self.address = None
        self.code = None
        self._on_close = on_close
        self._timer = hass.loop.call_later(PAIRING_SECONDS, self.close)

    @property
    def active(self):
        return self._timer is not None

    @callback
    def close(self):
        if self.active:
            self._timer.cancel()
            self._timer = None
            self.code = None
            self._on_close()

    def propose(self, address):
        if not self.active:
            return None
        if self.address is None:
            self.address = str(address)
            self.code = f"{secrets.randbelow(1_000_000):06d}"
        return self.code if self.address == str(address) else None


def cloud_api(hass):
    """Cloud is optional. Do not import its dependencies on LAN-only installs."""
    if "cloud" not in hass.config.components:
        return None
    from homeassistant.components import cloud

    return cloud if cloud.async_active_subscription(hass) else None


def cloud_errors(hass):
    """Include the provider’s errors only when its component is loaded."""
    errors = (HomeAssistantError, ClientError, TimeoutError, ValueError, KeyError)
    if "cloud" in hass.config.components:
        from hass_nabucasa.exceptions import NabuCasaBaseError

        return (*errors, NabuCasaBaseError)
    return errors


async def retire_cloud_hook(hass, hook):
    """The local handler is retired even when the cloud service is unavailable."""
    if hook and (cloud := cloud_api(hass)):
        try:
            await cloud.async_delete_cloudhook(hass, hook)
        except cloud_errors(hass):
            # A removed hook, expired connection or outage must not block revocation.
            return
