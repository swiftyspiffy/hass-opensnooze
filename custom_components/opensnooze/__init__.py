"""Local push integration for the OpenSnooze app."""

import asyncio
import json
import logging
from functools import partial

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
from homeassistant.util.aiohttp import MockRequest

from .access import (
    CLOUD_HOOK,
    DEVICES,
    PairingWindow,
    client_address,
    is_tailscale,
    retire_cloud_hook,
)
from .device import Device
from .history import ALLOW_REPLAY, merge_history
from .protocol import parse, parse_machine

DOMAIN = "opensnooze"
MAX_BODY_BYTES = 4096
MAX_MACHINES = 32
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
PLATFORMS = [Platform.BINARY_SENSOR, Platform.SENSOR, Platform.EVENT, Platform.CALENDAR]
_LOGGER = logging.getLogger(__name__)


def storage(hass, entry):
    return Store(
        hass, 1, f"{DOMAIN}.{entry.entry_id}", private=True, atomic_writes=True
    )


class Receiver:
    """Route a paired phone's updates to its existing entities and each machine."""

    def __init__(self, hass, entry):
        self.hass = hass
        self.entry = entry
        self.approved = entry.options.get(DEVICES, {})
        self.window = None
        self.closed = False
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
        self.closed = True
        if self.window:
            self.window.close()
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

    @callback
    def register(self):
        webhook.async_register(
            self.hass,
            DOMAIN,
            self.entry.title,
            self.entry.data["webhook_id"],
            self.handle,
            local_only=not self.approved and self.window is None,
            allowed_methods={"POST"},
        )

    @callback
    def _refresh(self):
        if not self.closed and not self.approved:
            webhook.async_unregister(self.hass, self.entry.data["webhook_id"])
            self.register()

    @callback
    def discover(self):
        if self.window:
            self.window.close()

        @callback
        def finish():
            self.window = None
            self._refresh()

        self.window = PairingWindow(self.hass, finish)
        self._refresh()
        return self.window

    async def handle_cloud(self, hass, webhook_id, request):
        # Only Core's cloud relay sets this source. A direct request, forwarded
        # header, missing IP or websocket call cannot select the cloud route.
        if not isinstance(request, MockRequest) or request.mock_source != "cloud":
            return web.Response(status=200)
        return await self._process(request)

    async def handle(self, hass, webhook_id, request):
        # Use only the address resolved by Home Assistant's trusted proxy middleware.
        remote = client_address(request.remote)
        if is_cloud_connection(hass) or remote is None:
            return web.Response(status=200)
        if is_tailscale(remote):
            if str(remote) not in self.approved:
                if self.window:
                    return await self._process(request, self.window, remote)
                return web.Response(status=200)
        elif not network_util.is_local(remote):
            return web.Response(status=200)
        return await self._process(request)

    async def _process(self, request, window=None, remote=None):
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
        if window is not None:
            if (
                kind == "test"
                and payload.get("simulated") is True
                and (code := window.propose(remote))
            ):
                return web.Response(
                    status=202, headers={"X-OpenSnooze-Pairing-Code": code}
                )
            return web.Response(status=200)
        async with self.lock:
            status = await self.receive(
                machine_id, machine_type, kind, values, ident, instant, now
            )
        return web.Response(status=status)

    async def receive(
        self, machine_id, machine_type, kind, values, ident, instant, now
    ):
        """Apply a validated message under the receiver lock."""
        if self.closed:
            return 503
        if kind == "session_history":
            return await self.receive_history(machine_id, machine_type, values, ident)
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

    async def receive_history(self, machine_id, machine_type, values, ident):
        """Import past intervals without touching live entities unless explicitly requested."""
        machine = self.machines.get(machine_id)
        if machine and machine.machine_type != machine_type:
            return 409
        live = values["live"]
        if live:
            if not self.entry.options.get(ALLOW_REPLAY):
                return 403
            if any(
                d.state.get("therapy") or d.live
                for d in (self.phone, *self.machines.values())
            ):
                return 409
            if machine_id and not machine:
                if len(self.machines) >= MAX_MACHINES:
                    return 409
                machine = self.new_machine(machine_id, machine_type)
        history = merge_history(
            self.phone.state.get("history", []), values, machine_id, ident
        )
        if history is None:
            return 208
        state = {**self.phone.state, "history": history}
        machines = self.machines
        if machine and machine_id not in machines:
            machines = {**machines, machine_id: machine}
        # Persist the replay reservation before any real automation can run.
        try:
            await self.save(machines, {self.phone: state})
        except (HomeAssistantError, OSError):
            return 503
        self.phone.state = state
        self.phone.notify("session_history")
        if not live:
            return 204
        if machines is not self.machines:
            self.machines = machines
            for add_machine in self.platforms:
                await add_machine(machine)
        targets = [self.phone, machine] if machine else [self.phone]
        intervals = values["intervals"]

        def emit(started, original):
            for device in targets:
                device.replay = {
                    "replayed": True,
                    "original_time": original.isoformat(),
                    "source": values["source"],
                    "started": started,
                }
                # Never persist an artificial start or advance the real delivery clock.
                device.expire("replay", 16 * 3600)
                device.notify("session_started" if started else "session_ended")

        try:
            emit(True, intervals[0][0])
            await asyncio.sleep(1)
        finally:
            emit(False, intervals[-1][1])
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
    receiver.register()
    entry.async_on_unload(
        partial(webhook.async_unregister, hass, entry.data["webhook_id"])
    )
    if hook := entry.options.get(CLOUD_HOOK):
        webhook.async_register(
            hass,
            DOMAIN,
            entry.title + " (Cloud)",
            hook,
            receiver.handle_cloud,
            local_only=False,
            allowed_methods={"POST"},
        )
        entry.async_on_unload(partial(webhook.async_unregister, hass, hook))
    return True


async def async_unload_entry(hass, entry):
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass, entry):
    await retire_cloud_hook(hass, entry.options.get(CLOUD_HOOK))
    await storage(hass, entry).async_remove()
