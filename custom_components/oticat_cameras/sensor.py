"""Sensors: the relay's resource use, and each camera's last clip and settings."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    UnitOfInformation,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from . import CamerasConfigEntry
from .const import MOTION_SOURCES
from .entity import CamerasEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CamerasConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    entities: list[SensorEntity] = [
        RelayCpuSensor(coordinator),
        RelayMemorySensor(coordinator),
        RelayMemoryUsedSensor(coordinator),
        RelayThroughputSensor(coordinator),
        RelayThroughputPercentSensor(coordinator),
        RelayUptimeSensor(coordinator),
    ]
    for camera in coordinator.cameras():
        name = str(camera.get("name"))
        entities.extend(
            [
                CameraLastClipSensor(coordinator, name),
                CameraThroughputSensor(coordinator, name),
                CameraRetentionSensor(coordinator, name),
                CameraMotionSensor(coordinator, name),
                CameraModelSensor(coordinator, name),
                CameraLastErrorSensor(coordinator, name),
            ]
        )
    async_add_entities(entities)


class RelaySensor(CamerasEntity, SensorEntity):
    """A number read from the relay's own /stats."""

    _attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def native_value(self) -> float | None:
        stats = self.coordinator.stats
        return None if stats is None else stats.get(self._field)

    _field = ""


class RelayCpuSensor(RelaySensor):
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_suggested_display_precision = 1
    _attr_icon = "mdi:cpu-64-bit"
    _field = "cpu"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "cpu")


class RelayMemorySensor(RelaySensor):
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_suggested_display_precision = 1
    _attr_icon = "mdi:memory"
    _field = "mem"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "memory")


class RelayMemoryUsedSensor(RelaySensor):
    """Megabytes in use. The percentage is the sensor to watch; this is the line behind it."""

    _attr_native_unit_of_measurement = UnitOfInformation.MEGABYTES
    _attr_device_class = SensorDeviceClass.DATA_SIZE
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _field = "mem_used"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "memory_used")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        stats = self.coordinator.stats or {}
        return {"total": stats.get("mem_total")}


class RelayThroughputSensor(RelaySensor):
    """The payload this relay has been asked to carry, in Mb/s.

    This is the sum of every camera's measured peak, allocated when it was added or edited — not
    what is flowing right now. It is compared against the capacity of the relay's size by the
    percentage sensor and the problem flag.
    """

    _attr_native_unit_of_measurement = "Mb/s"
    _attr_suggested_display_precision = 2
    _attr_icon = "mdi:chart-bell-curve-cumulative"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "throughput")

    @property
    def native_value(self) -> float | None:
        return self.coordinator.throughput.get("allocated_mbps")


class RelayThroughputPercentSensor(RelaySensor):
    """Allocation against the relay's capacity. Over 100 % is where frames start to drop."""

    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_suggested_display_precision = 0
    _attr_icon = "mdi:speedometer"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "throughput_percent")

    @property
    def native_value(self) -> float | None:
        return self.coordinator.throughput.get("percent")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        throughput = self.coordinator.throughput
        return {
            "capacity_mbps": throughput.get("capacity_mbps"),
            "tier": throughput.get("tier"),
        }


class RelayUptimeSensor(RelaySensor):
    _attr_native_unit_of_measurement = UnitOfTime.SECONDS
    _attr_device_class = SensorDeviceClass.DURATION
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:timer-outline"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "uptime")

    @property
    def native_value(self) -> float | None:
        stats = self.coordinator.stats
        return None if stats is None else stats.get("uptime_s")


class CameraSensor(CamerasEntity, SensorEntity):
    """A field of one entry in the relay's /cameras list."""

    _field = ""

    def __init__(self, coordinator, key: str, camera: str) -> None:
        super().__init__(coordinator, key, camera)

    @property
    def native_value(self):
        data = self.camera_data
        return None if data is None else data.get(self._field)


class CameraLastClipSensor(CameraSensor):
    """When the newest clip was recorded. Stays put while the camera is quiet.

    A camera with motion configured that has not moved in hours shows a timestamp from hours ago;
    one whose motion source has died shows a timestamp that never advances at all.
    """

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_icon = "mdi:filmstrip"
    _field = "last_clip"

    def __init__(self, coordinator, camera: str) -> None:
        super().__init__(coordinator, "last_clip", camera)

    @property
    def native_value(self) -> datetime | None:
        raw = super().native_value
        if not isinstance(raw, str) or not raw:
            return None
        parsed = dt_util.parse_datetime(raw)
        return None if parsed is None else dt_util.as_utc(parsed)


class CameraThroughputSensor(CameraSensor):
    """The peak this camera has been allocated, in Mb/s."""

    _attr_native_unit_of_measurement = "Mb/s"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 2
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:chart-bell-curve-cumulative"
    _field = "throughput_mbps"

    def __init__(self, coordinator, camera: str) -> None:
        super().__init__(coordinator, "camera_throughput", camera)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self.camera_data or {}
        return {"measured_at": data.get("throughput_at")}


class CameraRetentionSensor(CameraSensor):
    """How many days of clips the relay keeps for this camera, as an S3 lifecycle rule."""

    _attr_native_unit_of_measurement = UnitOfTime.DAYS
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 0
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:calendar-range"
    _field = "retention_days"

    def __init__(self, coordinator, camera: str) -> None:
        super().__init__(coordinator, "retention", camera)


class CameraMotionSensor(CameraSensor):
    """Where this camera's motion signal comes from: its vendor API, ONVIF, or nothing."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = MOTION_SOURCES
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:motion-sensor"
    _field = "motion"

    def __init__(self, coordinator, camera: str) -> None:
        super().__init__(coordinator, "motion_mode", camera)

    @property
    def native_value(self) -> str | None:
        # A motion source this version does not know is "unknown", not an invalid state.
        value = super().native_value
        return value if value in MOTION_SOURCES else None


class CameraModelSensor(CameraSensor):
    """What the relay identified the camera as, when it could."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:cctv"
    _field = "model"

    def __init__(self, coordinator, camera: str) -> None:
        super().__init__(coordinator, "model", camera)


class CameraLastErrorSensor(CameraSensor):
    """The last ffmpeg or go2rtc error for this camera, verbatim.

    Disabled by default: it is empty on a healthy relay, and it is the first place to look when
    clips stop arriving.
    """

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:alert-circle-outline"
    _attr_entity_registry_enabled_default = False
    _field = "last_error"

    def __init__(self, coordinator, camera: str) -> None:
        super().__init__(coordinator, "last_error", camera)
