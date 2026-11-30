"""Oticat Cameras: a camera relay's motion, clips and resource use in Home Assistant.

One config entry is one relay. The relay holds the cameras, the motion detectors and the S3 clips;
this integration polls it for the two small documents that describe them, and links every device
back to dom.oti.cat/cameras, which is where the video is actually watched.

There is deliberately no live stream: the relay plays live over MSE to the page, and a second
consumer from Home Assistant would cost a t3's network credits and add nothing that the page does
not already do better. A still picture, a motion flag and a last-clip timestamp are what an
automation needs.
"""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr

from .const import DOMAIN
from .coordinator import CamerasCoordinator
from .entity import relay_device_info

PLATFORMS = [Platform.SENSOR, Platform.BINARY_SENSOR, Platform.BUTTON, Platform.CAMERA]

type CamerasConfigEntry = ConfigEntry[CamerasCoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: CamerasConfigEntry) -> bool:
    coordinator = CamerasCoordinator(hass, entry)
    # A relay that answers 401 is not a retry: it is a wrong or expired token, and the reauth flow
    # is the only way forward. An unreachable one is retried by the config entry machinery.
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    # Create the relay's device before any platform loads: the cameras point at it by registry id,
    # which is what HA expects now (`via_device` by identifier is deprecated).
    info = relay_device_info(coordinator)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers=info["identifiers"],
        name=info["name"],
        manufacturer=info["manufacturer"],
        model=info["model"],
        configuration_url=info["configuration_url"],
    )
    coordinator.relay_device_id = device.id
    # Scan interval and pictures are options, and both change which entities exist.
    entry.async_on_unload(entry.add_update_listener(_reload))
    # Cameras are added and removed on the page, not here, so a poll is also the discovery path:
    # a camera list that changed means the entities have to be rebuilt.
    known = _camera_names(coordinator)

    @callback
    def _watch() -> None:
        nonlocal known
        names = _camera_names(coordinator)
        if names == known:
            return
        known = names
        hass.async_create_task(hass.config_entries.async_reload(entry.entry_id))

    entry.async_on_unload(coordinator.async_add_listener(_watch))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


def _camera_names(coordinator: CamerasCoordinator) -> frozenset[str]:
    return frozenset(str(c.get("name")) for c in coordinator.cameras())


async def _reload(hass: HomeAssistant, entry: CamerasConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: CamerasConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
