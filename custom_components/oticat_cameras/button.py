"""A button that puts the cameras page one tap away."""

from __future__ import annotations

from homeassistant.components import persistent_notification
from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import CamerasConfigEntry
from .const import CAMERAS_URL, DOMAIN
from .entity import CamerasEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CamerasConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities([OpenCamerasButton(entry.runtime_data)])


class OpenCamerasButton(CamerasEntity, ButtonEntity):
    """Opens the cameras page.

    The device card's own link is the desktop answer; a phone has no device card, so this drops a
    notification with the link in it. It carries no action of its own: adding a camera, picking a
    brand and identifying it by IP are dialogs on the page, not configuration in Home Assistant.
    """

    _attr_icon = "mdi:cctv"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "open_cameras")

    async def async_press(self) -> None:
        persistent_notification.async_create(
            self.hass,
            f"[Open the cameras page]({CAMERAS_URL})",
            title="Oticat Cameras",
            notification_id=f"{DOMAIN}_{self.coordinator.entry.entry_id}_link",
        )
