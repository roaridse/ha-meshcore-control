"""MeshCore Control integration."""

from __future__ import annotations

import logging
from pathlib import Path
import re
from typing import Any
import uuid

import voluptuous as vol

from homeassistant.components import panel_custom, websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_registry as er

from .const import (
    CONF_ALERTS,
    CONF_AUTHORIZED_NODES,
    CONF_COMMANDS,
    CONF_LANGUAGE,
    DEFAULT_COOLDOWN,
    DEFAULT_LANGUAGE,
    DOMAIN,
    PLATFORMS,
)
from .runtime import MeshCoreControlRuntime

_LOGGER = logging.getLogger(__name__)

PANEL_URL = "/meshcore_control/meshcore-control-panel.js"
PANEL_PATH = "meshcore-control"
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
KEY_RE = re.compile(r"^[0-9a-fA-F]{12,64}$")
COMMAND_RE = re.compile(r"^[^!\n\r]{1,48}$")
VALID_ACTIONS = {"on", "off", "toggle"}
VALID_CONDITIONS = {"above", "below", "state"}


async def async_setup(hass: HomeAssistant, config: dict[str, Any]) -> bool:
    """Set up integration-wide resources."""
    hass.data.setdefault(DOMAIN, {})
    websocket_api.async_register_command(hass, websocket_overview)
    websocket_api.async_register_command(hass, websocket_update)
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
                "language": options.get(
                    CONF_LANGUAGE,
                    entry.data.get(CONF_LANGUAGE, DEFAULT_LANGUAGE),
                ),
                "last_activity": runtime.last_activity if runtime else None,
            }
        )
    known_nodes: dict[str, dict[str, str]] = {}
    entity_registry = er.async_get(hass)
    meshcore_entry_id = next(
        (
            entry.data.get("meshcore_entry_id")
            for entry in hass.config_entries.async_entries(DOMAIN)
        ),
        None,
    )
    meshcore_entry = (
        hass.config_entries.async_get_entry(meshcore_entry_id)
        if meshcore_entry_id
        else None
    )
    local_key = (
        str(meshcore_entry.data.get("pubkey", "")).lower() if meshcore_entry else ""
    )
    for state in hass.states.async_all("binary_sensor"):
        key = str(state.attributes.get("public_key", "")).lower()
        entity_entry = entity_registry.async_get(state.entity_id)
        if (
            not KEY_RE.fullmatch(key)
            or entity_entry is None
            or entity_entry.config_entry_id != meshcore_entry_id
            or (local_key and local_key.startswith(key[:12]))
        ):
            continue
        name = str(state.attributes.get("friendly_name", key))
        if name.lower().endswith(" messages"):
            name = name[:-9]
        known_nodes[key] = {"key": key, "name": name}
    connection.send_result(
        msg["id"],
        {
            "entries": entries,
            "known_nodes": sorted(
                known_nodes.values(), key=lambda node: node["name"].casefold()
            ),
        },
    )


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/update",
        vol.Required("entry_id"): str,
        vol.Required("action"): vol.In(
            [
                "save_node",
                "delete_node",
                "save_command",
                "delete_command",
                "save_alert",
                "delete_alert",
                "save_settings",
            ]
        ),
        vol.Optional("item"): dict,
        vol.Optional("item_id"): str,
    }
)
@websocket_api.require_admin
@callback
def websocket_update(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Create, edit, or remove panel configuration."""
    entry = hass.config_entries.async_get_entry(msg["entry_id"])
    if entry is None or entry.domain != DOMAIN:
        connection.send_error(msg["id"], "entry_not_found", "Entry not found")
        return

    options = _copy_options(entry)
    try:
        _apply_panel_update(options, msg)
    except ValueError as err:
        connection.send_error(msg["id"], "invalid_config", str(err))
        return

    hass.config_entries.async_update_entry(entry, options=options)
    connection.send_result(msg["id"], {"success": True})


def _copy_options(entry: ConfigEntry) -> dict[str, Any]:
    """Copy nested config-entry options before changing them."""
    return {
        CONF_LANGUAGE: entry.options.get(
            CONF_LANGUAGE, entry.data.get(CONF_LANGUAGE, DEFAULT_LANGUAGE)
        ),
        CONF_AUTHORIZED_NODES: [
            dict(item) for item in entry.options.get(CONF_AUTHORIZED_NODES, [])
        ],
        CONF_COMMANDS: [
            {
                **item,
                "entities": list(item.get("entities", [])),
                "actions": list(item.get("actions", [])),
            }
            for item in entry.options.get(CONF_COMMANDS, [])
        ],
        CONF_ALERTS: [
            {**item, "recipients": list(item.get("recipients", []))}
            for item in entry.options.get(CONF_ALERTS, [])
        ],
    }


def _apply_panel_update(options: dict[str, Any], msg: dict[str, Any]) -> None:
    """Validate and apply one panel update to copied options."""
    action = msg["action"]
    item_id = msg.get("item_id")
    item = msg.get("item", {})

    if action == "save_settings":
        language = item.get("language")
        if language not in ("en", "nb"):
            raise ValueError("unsupported_language")
        options[CONF_LANGUAGE] = language
        return

    if action == "save_node":
        name = _clean_name(item.get("name"))
        key = str(item.get("key", "")).strip().lower()
        if not KEY_RE.fullmatch(key):
            raise ValueError("invalid_public_key")
        if any(
            node["key"][:12] == key[:12] and node["key"] != item_id
            for node in options[CONF_AUTHORIZED_NODES]
        ):
            raise ValueError("node_exists")
        replacement = {"name": name, "key": key}
        if item_id:
            _replace_by_key(options[CONF_AUTHORIZED_NODES], "key", item_id, replacement)
            if item_id != key:
                for alert in options[CONF_ALERTS]:
                    alert["recipients"] = [
                        key if recipient == item_id else recipient
                        for recipient in alert.get("recipients", [])
                    ]
        else:
            options[CONF_AUTHORIZED_NODES].append(replacement)
        return

    if action == "delete_node":
        _delete_by_key(options[CONF_AUTHORIZED_NODES], "key", item_id)
        for alert in options[CONF_ALERTS]:
            alert["recipients"] = [
                key for key in alert.get("recipients", []) if key != item_id
            ]
        return

    if action == "save_command":
        name = _clean_name(item.get("name"))
        command = " ".join(str(item.get("command", "")).lower().split())
        if not COMMAND_RE.fullmatch(command) or command.split(" ", 1)[0] in (
            "help",
            "hjelp",
            "status",
        ):
            raise ValueError("invalid_command")
        if any(
            existing["command"] == command and existing.get("id") != item_id
            for existing in options[CONF_COMMANDS]
        ):
            raise ValueError("command_exists")
        entities = _string_list(item.get("entities"))
        if not entities or any(not _valid_entity_id(entity) for entity in entities):
            raise ValueError("invalid_entities")
        actions = _string_list(item.get("actions"))
        if not actions or not set(actions).issubset(VALID_ACTIONS):
            raise ValueError("invalid_actions")
        replacement = {
            "id": item_id or uuid.uuid4().hex,
            "name": name,
            "command": command,
            "entities": entities,
            "actions": actions,
        }
        if item_id:
            _replace_by_key(options[CONF_COMMANDS], "id", item_id, replacement)
        else:
            options[CONF_COMMANDS].append(replacement)
        return

    if action == "delete_command":
        _delete_by_key(options[CONF_COMMANDS], "id", item_id)
        return

    if action == "save_alert":
        name = _clean_name(item.get("name"))
        entity_id = str(item.get("entity_id", "")).strip()
        if not _valid_entity_id(entity_id):
            raise ValueError("invalid_entity")
        condition = item.get("condition")
        if condition not in VALID_CONDITIONS:
            raise ValueError("invalid_condition")
        value = str(item.get("value", "")).strip()
        if not value:
            raise ValueError("missing_alert_value")
        if condition in ("above", "below"):
            try:
                float(value)
            except ValueError as err:
                raise ValueError("invalid_alert_value") from err
        recipients = _string_list(item.get("recipients"))
        known_keys = {node["key"] for node in options[CONF_AUTHORIZED_NODES]}
        if not recipients or not set(recipients).issubset(known_keys):
            raise ValueError("invalid_recipients")
        try:
            cooldown = int(item.get("cooldown", DEFAULT_COOLDOWN))
        except (TypeError, ValueError) as err:
            raise ValueError("invalid_cooldown") from err
        if not 0 <= cooldown <= 86400:
            raise ValueError("cooldown_range")
        replacement = {
            "id": item_id or uuid.uuid4().hex,
            "name": name,
            "entity_id": entity_id,
            "condition": condition,
            "value": value,
            "recipients": recipients,
            "cooldown": cooldown,
        }
        if item_id:
            _replace_by_key(options[CONF_ALERTS], "id", item_id, replacement)
        else:
            options[CONF_ALERTS].append(replacement)
        return

    if action == "delete_alert":
        _delete_by_key(options[CONF_ALERTS], "id", item_id)


def _clean_name(value: Any) -> str:
    """Validate a short display name."""
    name = str(value or "").strip()
    if not name or len(name) > 80:
        raise ValueError("invalid_name")
    return name


def _string_list(value: Any) -> list[str]:
    """Return a unique list of non-empty strings."""
    if not isinstance(value, list):
        return []
    return list(dict.fromkeys(str(item).strip() for item in value if str(item).strip()))


def _valid_entity_id(value: str) -> bool:
    """Return whether a string is a valid Home Assistant entity ID."""
    try:
        cv.entity_id(value)
    except vol.Invalid:
        return False
    return True


def _replace_by_key(
    items: list[dict[str, Any]], key: str, value: str, replacement: dict[str, Any]
) -> None:
    """Replace one configured item or reject a stale panel update."""
    for index, item in enumerate(items):
        if item.get(key) == value:
            items[index] = replacement
            return
    raise ValueError("stale_item")


def _delete_by_key(items: list[dict[str, Any]], key: str, value: str | None) -> None:
    """Delete one configured item or reject a stale panel update."""
    for index, item in enumerate(items):
        if item.get(key) == value:
            del items[index]
            return
    raise ValueError("stale_item")
