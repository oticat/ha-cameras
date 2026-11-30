"""Base entity: one device for the relay, one child device per camera."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CAMERAS_URL, DOMAIN
from .coordinator import CamerasCoordinator


def relay_device_info(coordinator: CamerasCoordinator) -> DeviceInfo:
    stats = coordinator.stats or {}
    tier = (stats.get("throughput") or {}).get("tier")
    return DeviceInfo(
        identifiers={(DOMAIN, coordinator.entry.entry_id)},
        name=coordinator.entry.title,
        manufacturer="oti.cat",
        model=f"Camera relay ({tier})" if tier else "Camera relay",
        # The device card's link: adding a camera, watching it and the timeline all live here.
        configuration_url=CAMERAS_URL,
    )


def camera_device_info(coordinator: CamerasCoordinator, camera: dict) -> DeviceInfo:
    name = str(camera.get("name"))
    model = camera.get("model") or None
    return DeviceInfo(
        identifiers={(DOMAIN, f"{coordinator.entry.entry_id}:{name}")},
        name=name,
        manufacturer="oti.cat",
        model=model or "Camera",
        # The relay device is created before any platform loads, so its registry id is known.
        via_device_id=coordinator.relay_device_id,
        configuration_url=CAMERAS_URL,
    )


class CamerasEntity(CoordinatorEntity[CamerasCoordinator]):
    """An entity on the relay, or on one of its cameras when `camera` is set.

    A camera that is removed from the relay disappears from `/cameras`; its entities stay
    registered but go unavailable rather than vanishing with their history.
    """

    _attr_has_entity_name = True

    def __init__(self, coordinator: CamerasCoordinator, key: str, camera: str | None = None) -> None:
        super().__init__(coordinator)
        self._camera = camera
        self._attr_translation_key = key
        if camera is None:
            self._attr_unique_id = f"{coordinator.entry.entry_id}_{key}"
            self._attr_device_info = relay_device_info(coordinator)
        else:
            self._attr_unique_id = f"{coordinator.entry.entry_id}_{camera}_{key}"
            found = coordinator.camera(camera)
            self._attr_device_info = camera_device_info(
                coordinator, found or {"name": camera}
            )

    @property
    def camera_data(self) -> dict | None:
        if self._camera is None:
            return None
        return self.coordinator.camera(self._camera)

    @property
    def available(self) -> bool:
        if not super().available:
            return False
        return self._camera is None or self.camera_data is not None
