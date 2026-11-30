"""The camera itself: a still picture, never a live stream.

Watching a camera is what dom.oti.cat/cameras is for — the modal plays the relay's own MSE/HLS
player, with the day timeline beside it. What Home Assistant needs is the other half: a picture on
a dashboard, and `camera.snapshot` inside an automation, so that a motion trigger can keep a frame
in `www/` and send it to a phone.

So this entity implements `async_camera_image` and advertises no `STREAM` feature. The relay
grabs the frame through go2rtc and caches it for 15 s; this side adds a 10 s cache of its own so a
dashboard with several viewers does not turn one cache into five.
"""

from __future__ import annotations

import asyncio
import time

import aiohttp

from homeassistant.components.camera import Camera, CameraEntityFeature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import CamerasConfigEntry
from .const import CONF_PICTURES, DEFAULT_PICTURES
from .entity import CamerasEntity

IMAGE_TIMEOUT = aiohttp.ClientTimeout(total=25)
CACHE_SECONDS = 10


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CamerasConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    if not entry.options.get(CONF_PICTURES, DEFAULT_PICTURES):
        return
    coordinator = entry.runtime_data
    async_add_entities(
        OticatCamera(coordinator, str(camera.get("name")))
        for camera in coordinator.cameras()
    )


class OticatCamera(CamerasEntity, Camera):
    """One camera's still image."""

    _attr_supported_features = CameraEntityFeature(0)
    # No name of its own: the entity is the device, so it appears as camera.<camera>.
    _attr_name = None

    def __init__(self, coordinator, camera: str) -> None:
        super().__init__(coordinator, "camera", camera)
        # CoordinatorEntity's __init__ does not chain to Camera's, and Camera's is what sets up
        # `_webrtc_provider` — without it the entity fails to be added at all.
        Camera.__init__(self)
        # No translation key and no name: the entity is the device, so it is camera.<camera>.
        self._attr_translation_key = None
        self._image: bytes | None = None
        self._image_at = 0.0

    @property
    def is_recording(self) -> bool:
        data = self.camera_data
        return bool(data and data.get("recording"))

    async def async_camera_image(
        self, width: int | None = None, height: int | None = None
    ) -> bytes | None:
        now = time.monotonic()
        if self._image is not None and now - self._image_at < CACHE_SECONDS:
            return self._image

        session = async_get_clientsession(self.hass)
        try:
            async with session.get(
                f"{self.coordinator.url}/snapshot",
                params={"name": self._camera},
                headers={"X-View-Token": self.coordinator.token},
                timeout=IMAGE_TIMEOUT,
            ) as res:
                if res.status != 200:
                    return None
                image = await res.read()
        except (aiohttp.ClientError, asyncio.TimeoutError):
            return None

        if not image:
            return None
        self._image = image
        self._image_at = now
        return image
