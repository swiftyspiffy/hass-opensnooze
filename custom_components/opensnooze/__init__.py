"""Local push integration for the OpenSnooze app."""

import asyncio
import json
import logging
from datetime import datetime, timedelta
from functools import partial

from aiohttp import web
from homeassistant.components import webhook
from homeassistant.const import Platform
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .protocol import parse

DOMAIN = "opensnooze"
MAX_BODY_BYTES = 4096
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
PLATFORMS = [Platform.BINARY_SENSOR, Platform.SENSOR, Platform.EVENT]
_LOGGER = logging.getLogger(__name__)


def storage(hass, entry):
    return Store(
        hass, 1, f"{DOMAIN}.{entry.entry_id}", private=True, atomic_writes=True
    )


class Receiver:
    """Keep the most recent summary, bounded delivery IDs and observed state."""

    def __init__(self, hass, entry):
        self.hass = hass
        self.store = storage(hass, entry)
        self.state = {}
        self.live = {}
        self.listeners = set()
        self.lock = asyncio.Lock()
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

    async def restore(self):
        self.state = await self.store.async_load() or {}
        for key in ("therapy", "connected"):
            if key in self.state:
                age = dt_util.utcnow() - datetime.fromisoformat(self.state[key + "_at"])
                self.expire(
                    key, timedelta(hours=16).total_seconds() - age.total_seconds()
                )

    async def handle(self, hass, webhook_id, request):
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
            if kind == "live":
                self.live = values
                self.expire("live", 100)
                self.notify()
                return web.Response(status=204)
            seen = self.state.get("ids", [])
            if ident in seen:
                return web.Response(status=204)
            new = {
                **self.state,
                "ids": [*seen[-127:], ident],
                "last_update": now.isoformat(),
            }
            if kind == "night_saved":
                previous = self.state.get("night", {})
                if values["date"] < previous.get("date", ""):
                    return web.Response(status=204)
                if values["date"] == previous.get("date"):
                    if previous["partial"] is False and values["partial"] is True:
                        return web.Response(status=204)
                    if instant < datetime.fromisoformat(self.state["night_at"]):
                        return web.Response(status=204)
                new["night"] = values
                new["night_at"] = instant.isoformat()
            else:
                for key, value in values.items():
                    if key + "_at" in new and instant < datetime.fromisoformat(
                        new[key + "_at"]
                    ):
                        return web.Response(status=204)
                    new[key] = value
                    new[key + "_at"] = instant.isoformat()
            try:
                await self.store.async_save(new)
            except (HomeAssistantError, OSError):
                _LOGGER.error("Unable to persist the OpenSnooze update")
                return web.Response(status=503)
            self.state = new
            for key in ("therapy", "connected"):
                if key in values:
                    self.expire(key, 16 * 3600)
                    if not values[key]:
                        self.expire("live", 0)
            self.notify(kind)
        return web.Response(status=204)


async def async_setup_entry(hass, entry):
    receiver = entry.runtime_data = Receiver(hass, entry)
    await receiver.restore()
    entry.async_on_unload(receiver.close)
    hook = entry.data["webhook_id"]
    webhook.async_register(
        hass,
        DOMAIN,
        entry.title,
        hook,
        receiver.handle,
        local_only=True,
        allowed_methods={"POST"},
    )
    entry.async_on_unload(partial(webhook.async_unregister, hass, hook))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass, entry):
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass, entry):
    await storage(hass, entry).async_remove()
