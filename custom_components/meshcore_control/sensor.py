"""Activity sensor for MeshCore Control."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, SIGNAL_ACTIVITY


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the last activity sensor."""
    runtime = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([MeshCoreControlActivitySensor(entry, runtime.last_activity)])


class MeshCoreControlActivitySensor(SensorEntity):
    """Expose the latest command or alert."""

    _attr_has_entity_name = True
    _attr_name = "Last activity"
    _attr_icon = "mdi:message-text-fast"

    def __init__(self, entry: ConfigEntry, activity: dict[str, Any] | None) -> None:
        self._entry = entry
        self._attr_unique_id = f"{entry.entry_id}_last_activity"
        self._activity = activity

    async def async_added_to_hass(self) -> None:
        """Connect to runtime updates."""
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass,
                f"{SIGNAL_ACTIVITY}_{self._entry.entry_id}",
                self._activity_updated,
            )
        )

    @callback
    def _activity_updated(self, activity: dict[str, Any]) -> None:
        self._activity = activity
        self.async_write_ha_state()

    @property
    def native_value(self) -> str | None:
        """Return the latest result."""
        return self._activity["result"] if self._activity else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return details about the latest activity."""
        return self._activity or {}
