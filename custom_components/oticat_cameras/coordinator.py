"""Polls a camera relay for its cameras, its motion state and its resource use.

The relay is the media server: go2rtc plus the agent that owns the cameras. This side never
touches video — the live player and the timeline stay on dom.oti.cat — it only reads two small
JSON documents every `scan_interval` seconds:

- `/cameras` — the camera list, each one carrying `motion_active`, `recording`, `last_clip`, its
  model and its retention;
- `/stats` — CPU, memory and the throughput this relay has been committed to, against the
  capacity of its size.

Both are local state on the relay (no camera is contacted for either), so a 15-second poll costs
the box nothing. The token is a relay-scoped viewer token: it is the same credential the page's
server-side proxy uses, and it is checked by the relay's signature alone.
"""

from __future__ import annotations

import asyncio
from datetime import timedelta
import logging
from typing import Any

import aiohttp

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    CONF_SCAN_INTERVAL,
    CONF_TOKEN,
    CONF_URL,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
)

_LOGGER = logging.getLogger(__name__)

REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=20)


class CamerasCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """One relay, polled as a whole: cameras and stats change together."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.entry = entry
        self.url = str(entry.data[CONF_URL]).rstrip("/")
        self.token = str(entry.data[CONF_TOKEN])
        # Set by __init__ once the relay's device exists; cameras hang off it.
        self.relay_device_id: str | None = None
        self._session = async_get_clientsession(hass)
        interval = entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(seconds=int(interval)),
        )

    async def _async_update_data(self) -> dict[str, Any]:
        # A camera list is the reason this integration exists; without it there is nothing to show.
        cameras = await self._get("/cameras")
        # Resource use is valuable but not worth blanking every motion sensor over: a relay that
        # answers /cameras and not /stats is degraded, not gone.
        stats: dict[str, Any] | None
        try:
            stats = await self._get("/stats")
        except ConfigEntryAuthFailed:
            raise
        except UpdateFailed as err:
            _LOGGER.debug("Relay %s: /stats unavailable: %s", self.url, err)
            stats = None

        return {
            "cameras": cameras.get("cameras") or [],
            "stats": stats,
            "throughput": (stats or {}).get("throughput") or cameras.get("throughput") or {},
        }

    async def _get(self, path: str) -> dict[str, Any]:
        try:
            async with self._session.get(
                f"{self.url}{path}",
                headers={"X-View-Token": self.token},
                timeout=REQUEST_TIMEOUT,
            ) as res:
                if res.status in (401, 403):
                    raise ConfigEntryAuthFailed(f"The relay rejected the token for {path}")
                if res.status != 200:
                    raise UpdateFailed(f"{path} answered {res.status}")
                body = await res.json(content_type=None)
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            raise UpdateFailed(f"Cannot reach {self.url}: {err}") from err
        if not isinstance(body, dict):
            raise UpdateFailed(f"{path} answered something that is not a JSON object")
        return body

    def camera(self, name: str) -> dict[str, Any] | None:
        """The relay's own record for one camera, or None if it has been removed."""
        for camera in self.data.get("cameras") or []:
            if camera.get("name") == name:
                return camera
        return None

    def cameras(self) -> list[dict[str, Any]]:
        return self.data.get("cameras") or []

    @property
    def stats(self) -> dict[str, Any] | None:
        return self.data.get("stats")

    @property
    def throughput(self) -> dict[str, Any]:
        return self.data.get("throughput") or {}
