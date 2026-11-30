"""Motion, recording and the relay's own problem flag."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import CamerasConfigEntry
from .entity import CamerasEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CamerasConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    entities: list[BinarySensorEntity] = [RelayProblemSensor(coordinator)]
    for camera in coordinator.cameras():
        name = str(camera.get("name"))
        entities.append(CameraMotionBinarySensor(coordinator, name))
        entities.append(CameraRecordingBinarySensor(coordinator, name))
    async_add_entities(entities)


class CameraMotionBinarySensor(CamerasEntity, BinarySensorEntity):
    """Motion, as the relay's own detector reports it.

    The relay polls the camera (Reolink), long-polls its ONVIF event service or receives the
    DoorBird's push, and writes `motion_active` back into `/cameras`. This entity is that flag:
    at most one poll interval behind, never a second probe of the camera.
    """

    _attr_device_class = BinarySensorDeviceClass.MOTION
    _attr_icon = "mdi:motion-sensor"

    def __init__(self, coordinator, camera: str) -> None:
        super().__init__(coordinator, "motion", camera)

    @property
    def is_on(self) -> bool | None:
        data = self.camera_data
        if data is None:
            return None
        return bool(data.get("motion_active"))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self.camera_data or {}
        return {
            "source": data.get("motion"),
            "record": data.get("record"),
        }


class CameraRecordingBinarySensor(CamerasEntity, BinarySensorEntity):
    """Whether a clip is being written right now."""

    _attr_device_class = BinarySensorDeviceClass.RUNNING
    _attr_icon = "mdi:record-rec"

    def __init__(self, coordinator, camera: str) -> None:
        super().__init__(coordinator, "recording", camera)

    @property
    def is_on(self) -> bool | None:
        data = self.camera_data
        if data is None:
            return None
        return bool(data.get("recording"))


class RelayProblemSensor(CamerasEntity, BinarySensorEntity):
    """On when the relay carries more than its size can handle.

    Every camera's peak is allocated when it is added; a relay at 122 % is committed past what its
    network baseline sustains, so frames are already being dropped on the busiest camera even
    though every stream still "works". The fix is a larger tier or one camera fewer, and both are
    one click on the cameras page.
    """

    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_icon = "mdi:speedometer-slow"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "over_capacity")

    @property
    def is_on(self) -> bool | None:
        percent = self.coordinator.throughput.get("percent")
        if percent is None:
            return None
        return float(percent) > 100

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        throughput = self.coordinator.throughput
        return {
            "allocated_mbps": throughput.get("allocated_mbps"),
            "capacity_mbps": throughput.get("capacity_mbps"),
            "percent": throughput.get("percent"),
            "tier": throughput.get("tier"),
        }
