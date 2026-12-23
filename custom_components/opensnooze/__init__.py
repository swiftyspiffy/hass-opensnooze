"""Local push integration for the OpenSnooze app."""

import asyncio
import json
import logging
from functools import partial
from ipaddress import IPv4Address, IPv4Network, ip_address

from aiohttp import web
from homeassistant.components import webhook
from homeassistant.const import Platform
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.network import is_cloud_connection
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util
from homeassistant.util import network as network_util

from .device import Device
from .protocol import parse, parse_machine

DOMAIN = "opensnooze"
CONF_TAILSCALE_IP = "tailscale_ip"
TAILSCALE_NETWORK = IPv4Network("100.64.0.0/10")
MAX_BODY_BYTES = 4096
MAX_MACHINES = 32
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
PLATFORMS = [Platform.BINARY_SENSOR, Platform.SENSOR, Platform.EVENT]
_LOGGER = logging.getLogger(__name__)


def tailscale_address(value):
    """Only one explicit IPv4 address can extend the local network check."""
    if not isinstance(value, str):
        return None
    try:
        address = IPv4Address(value)
    except ValueError:
        return None
    return address if address in TAILSCALE_NETWORK else None


def storage(hass, entry):
    return Store(
        hass, 1, f"{DOMAIN}.{entry.entry_id}", private=True, atomic_writes=True
    )


class Receiver:
    """Route a paired phone's updates to its existing entities and each machine."""

    def __init__(self, hass, entry):
        self.hass = hass
        self.entry = entry
        self.tailscale_ip = tailscale_address(entry.options.get(CONF_TAILSCALE_IP))
        self.store = storage(hass, entry)
        self.lock = asyncio.Lock()
        self.phone = Device(hass, entry)
        hub = dr.async_get(hass).async_get_or_create(
            config_entry_id=entry.entry_id,
            identifiers=self.phone.info.identifiers,
            name=entry.title,
            manufacturer="OpenSnooze",
        )
        self.hub_id = hub.id
        self.machines = {}
        self.platforms = []

    @callback
    def close(self):
        self.phone.close()
        for machine in self.machines.values():
            machine.close()

    async def restore(self):
        # Keep the original phone state at the top level for existing pairings.
        saved = await self.store.async_load() or {}
        for machine_id, record in saved.pop("machines", {}).items():
            machine = Device(
                self.hass,
                self.entry,
                machine_id=machine_id,
                machine_type=record["type"],
                number=record["number"],
                via=self.hub_id,
            )
            machine.restore(record["state"])
            self.machines[machine_id] = machine
        self.phone.restore(saved)

    async def save(self, machines, changes):
        """Commit both views together, including discovery on a first live sample."""
        await self.store.async_save(
            {
                **changes.get(self.phone, self.phone.state),
                "machines": {
                    key: {
                        "type": machine.machine_type,
                        "number": machine.number,
                        "state": changes.get(machine, machine.state),
                    }
                    for key, machine in machines.items()
                },
            }
        )

    def new_machine(self, machine_id, machine_type):
        used = {
            m.number for m in self.machines.values() if m.machine_type == machine_type
        }
        number = next(i for i in range(1, MAX_MACHINES + 1) if i not in used)
        return Device(
            self.hass,
            self.entry,
            machine_id=machine_id,
            machine_type=machine_type,
            number=number,
            via=self.hub_id,
        )

    async def handle(self, hass, webhook_id, request):
        # Core enforces local_only for default pairings. With a phone exception,
        # use the client address already resolved by HA's trusted proxy handling.
        if self.tailscale_ip is not None:
            if is_cloud_connection(hass) or request.remote is None:
                return web.Response(status=200)
            try:
                remote = ip_address(request.remote)
            except ValueError:
                return web.Response(status=200)
            if remote != self.tailscale_ip and not network_util.is_local(remote):
                # Match Core's response for a blocked or unknown webhook.
                return web.Response(status=200)
        if (
            request.headers.get("Content-Type", "").partition(";")[0].strip().lower()
            != "application/json"
        ):
            return web.Response(status=415)
        try:
            # Bound the decoded request stream even when Content-Length is absent.
            stream = request.content
            body = bytearray()
            while chunk := await stream.read(MAX_BODY_BYTES + 1 - len(body)):
                body.extend(chunk)
                if len(body) > MAX_BODY_BYTES:
                    return web.Response(status=413)
            payload = json.loads(body.decode("utf-8"))
            now = dt_util.utcnow()
            kind, values, ident, instant = parse(payload, now)
            machine_id, machine_type = parse_machine(payload)
        except (
            ValueError,
            KeyError,
            AttributeError,
            OverflowError,
            TypeError,
            RecursionError,
        ):
            return web.Response(status=400)
        async with self.lock:
            status = await self.receive(
                machine_id, machine_type, kind, values, ident, instant, now
            )
        return web.Response(status=status)

    async def receive(
        self, machine_id, machine_type, kind, values, ident, instant, now
    ):
        """Apply a validated message under the receiver lock."""
        machine = self.machines.get(machine_id)
        discovered = machine_id is not None and machine is None
        if discovered:
            if len(self.machines) >= MAX_MACHINES:
                return 409
            machine = self.new_machine(machine_id, machine_type)
        elif machine and machine.machine_type != machine_type:
            return 409

        changes = {}
        if machine:
            state = machine.next_state(kind, values, ident, instant, now)
            if state is None:
                return 204
            changes[machine] = state
            ident = f"{machine_id}/{ident}"
        # A newer report on the phone must not suppress another machine's night.
        state = self.phone.next_state(kind, values, ident, instant, now)
        if state is not None:
            changes[self.phone] = state
        if not changes:
            return 204

        if discovered or kind != "live":
            machines = self.machines
            if discovered:
                machines = {**machines, machine_id: machine}
            try:
                await self.save(machines, changes)
            except (HomeAssistantError, OSError):
                _LOGGER.error("Unable to persist the OpenSnooze update")
                return 503
            if discovered:
                self.machines = machines
                # Install the event entity before emitting its first update.
                for add_machine in self.platforms:
                    await add_machine(machine)
        for device, state in changes.items():
            device.apply(kind, values, state)
        return 204


async def async_remove_config_entry_device(hass, entry, device_entry):
    """Forget a machine without replacing the phone pairing or its siblings."""
    if not (receiver := getattr(entry, "runtime_data", None)):
        return False
    async with receiver.lock:
        for key, machine in receiver.machines.items():
            if (DOMAIN, machine.identifier) in device_entry.identifiers:
                machines = receiver.machines.copy()
                del machines[key]
                await receiver.save(machines, {})
                receiver.machines = machines
                machine.close()
                return True
    return False


async def async_setup_entry(hass, entry):
    receiver = entry.runtime_data = Receiver(hass, entry)
    entry.async_on_unload(receiver.close)
    await receiver.restore()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    hook = entry.data["webhook_id"]
    webhook.async_register(
        hass,
        DOMAIN,
        entry.title,
        hook,
        receiver.handle,
        local_only=receiver.tailscale_ip is None,
        allowed_methods={"POST"},
    )
    entry.async_on_unload(partial(webhook.async_unregister, hass, hook))
    return True


async def async_unload_entry(hass, entry):
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass, entry):
    await storage(hass, entry).async_remove()
