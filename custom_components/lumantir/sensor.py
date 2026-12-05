"""Lumantir sensors: world risk, events in your country, highest event level and, on plans that include it, tension."""
from __future__ import annotations

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, NAME, SITE_URL, VERSION
from .coordinator import LumantirCoordinator
from .logic import LEVEL_OPTIONS, events_state, highest_state, risk_state, tension_state


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    coordinator: LumantirCoordinator = hass.data[DOMAIN][entry.entry_id]
    entities: list[SensorEntity] = [WorldRisk(coordinator, entry), EventsNearYou(coordinator, entry), HighestLevel(coordinator, entry)]
    if coordinator.data is not None and coordinator.data.tension is not None:
        entities.append(Tension(coordinator, entry))
    async_add_entities(entities)


class LumantirSensor(CoordinatorEntity[LumantirCoordinator], SensorEntity):
    _attr_has_entity_name = True

    def __init__(self, coordinator: LumantirCoordinator, entry: ConfigEntry, key: str, name: str, icon: str) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_name = name
        self._attr_icon = icon
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, entry.entry_id)}, name=NAME, manufacturer=NAME,
                                            model="The world, live", sw_version=VERSION,
                                            entry_type=DeviceEntryType.SERVICE, configuration_url=SITE_URL)


class WorldRisk(LumantirSensor):
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator, entry):
        super().__init__(coordinator, entry, "world_risk", "World risk", "mdi:earth")

    @property
    def native_value(self):
        return risk_state(self.coordinator.data)[0]

    @property
    def extra_state_attributes(self):
        return risk_state(self.coordinator.data)[1]


class EventsNearYou(LumantirSensor):
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = "events"

    def __init__(self, coordinator, entry):
        super().__init__(coordinator, entry, "events_in_your_country", "Events in your country", "mdi:alert-decagram")

    @property
    def native_value(self):
        return events_state(self.coordinator.data, self.coordinator.country)[0]

    @property
    def extra_state_attributes(self):
        return events_state(self.coordinator.data, self.coordinator.country)[1]


class HighestLevel(LumantirSensor):
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = LEVEL_OPTIONS

    def __init__(self, coordinator, entry):
        super().__init__(coordinator, entry, "highest_event_level", "Highest event level", "mdi:alert")

    @property
    def native_value(self):
        return highest_state(self.coordinator.data)


class Tension(LumantirSensor):
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator, entry):
        super().__init__(coordinator, entry, "tension", "Tension", "mdi:radar")

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.data is not None and self.coordinator.data.tension is not None

    @property
    def native_value(self):
        return tension_state(self.coordinator.data)[0]

    @property
    def extra_state_attributes(self):
        return tension_state(self.coordinator.data)[1]
