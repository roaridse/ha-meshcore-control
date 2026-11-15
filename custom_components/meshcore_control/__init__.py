"""MeshCore Control integration."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import voluptuous as vol

from homeassistant.components import panel_custom, websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv

from .const import DOMAIN, PLATFORMS
from .runtime import MeshCoreControlRuntime

_LOGGER = logging.getLogger(__name__)

PANEL_URL = "/meshcore_control/meshcore-control-panel.js"
PANEL_PATH = "meshcore-control"
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: dict[str, Any]) -> bool:
    """Set up integration-wide resources."""
    hass.data.setdefault(DOMAIN, {})
    websocket_api.async_register_command(hass, websocket_overview)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up MeshCore Control from a config entry."""
    runtime = MeshCoreControlRuntime(hass, entry)
    hass.data[DOMAIN][entry.entry_id] = runtime
    await runtime.async_start()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload_entry))

    if not hass.data[DOMAIN].get("panel_registered"):
        await _async_register_panel(hass)
        hass.data[DOMAIN]["panel_registered"] = True
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if not unload_ok:
        return False
    runtime: MeshCoreControlRuntime = hass.data[DOMAIN].pop(entry.entry_id)
    await runtime.async_stop()
    return True


async def _async_reload_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload after options change."""
    await hass.config_entries.async_reload(entry.entry_id)


async def _async_register_panel(hass: HomeAssistant) -> None:
    """Register the admin-only sidebar overview."""
    panel_file = Path(__file__).parent / "frontend" / "meshcore-control-panel.js"
    await hass.http.async_register_static_paths(
        [StaticPathConfig(PANEL_URL, str(panel_file), cache_headers=False)]
    )
    await panel_custom.async_register_panel(
        hass=hass,
        webcomponent_name="meshcore-control-panel",
        frontend_url_path=PANEL_PATH,
        module_url=PANEL_URL,
        sidebar_title="MeshCore Control",
        sidebar_icon="mdi:radio-handheld",
        require_admin=True,
        config={},
    )


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/overview"})
@websocket_api.require_admin
@callback
def websocket_overview(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Return panel overview data."""
    entries = []
    for entry in hass.config_entries.async_entries(DOMAIN):
        runtime = hass.data.get(DOMAIN, {}).get(entry.entry_id)
        options = entry.options
        entries.append(
            {
                "entry_id": entry.entry_id,
                "title": entry.title,
                "nodes": options.get("authorized_nodes", []),
                "commands": options.get("commands", []),
                "alerts": options.get("alerts", []),
                "last_activity": runtime.last_activity if runtime else None,
            }
        )
    connection.send_result(msg["id"], {"entries": entries})
