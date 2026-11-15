"""Config and options flows for MeshCore Control."""

from __future__ import annotations

import re
import uuid
from typing import Any

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import (
    CONF_ALERTS,
    CONF_AUTHORIZED_NODES,
    CONF_COMMANDS,
    CONF_LANGUAGE,
    CONF_MESHCORE_ENTRY_ID,
    DEFAULT_COOLDOWN,
    DEFAULT_LANGUAGE,
    DOMAIN,
)

KEY_RE = re.compile(r"^[0-9a-fA-F]{12,64}$")
COMMAND_RE = re.compile(r"^[^!\n\r]{1,48}$")


class MeshCoreControlConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle the initial setup flow."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None):
        """Choose the MeshCore connection and reply language."""
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")

        meshcore_entries = self.hass.config_entries.async_entries("meshcore")
        if not meshcore_entries:
            return self.async_abort(reason="meshcore_required")

        if user_input is not None:
            await self.async_set_unique_id(DOMAIN)
            self._abort_if_unique_id_configured()
            return self.async_create_entry(
                title="MeshCore Control",
                data={
                    CONF_MESHCORE_ENTRY_ID: user_input[CONF_MESHCORE_ENTRY_ID],
                    CONF_LANGUAGE: user_input[CONF_LANGUAGE],
                },
                options={
                    CONF_LANGUAGE: user_input[CONF_LANGUAGE],
                    CONF_AUTHORIZED_NODES: [],
                    CONF_COMMANDS: [],
                    CONF_ALERTS: [],
                },
            )

        entry_options = [
            selector.SelectOptionDict(value=entry.entry_id, label=entry.title)
            for entry in meshcore_entries
        ]
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_MESHCORE_ENTRY_ID,
                        default=meshcore_entries[0].entry_id,
                    ): selector.SelectSelector(
                        selector.SelectSelectorConfig(options=entry_options)
                    ),
                    vol.Required(
                        CONF_LANGUAGE, default=DEFAULT_LANGUAGE
                    ): selector.SelectSelector(
                        selector.SelectSelectorConfig(
                            options=[
                                selector.SelectOptionDict(value="en", label="English"),
                                selector.SelectOptionDict(
                                    value="nb", label="Norsk bokmål"
                                ),
                            ]
                        )
                    ),
                }
            ),
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: config_entries.ConfigEntry):
        """Return the options flow."""
        return MeshCoreControlOptionsFlow()


class MeshCoreControlOptionsFlow(config_entries.OptionsFlow):
    """Manage nodes, commands, and alerts."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None):
        """Show the configuration menu."""
        options = self.config_entry.options
        menu = ["add_node"]
        if options.get(CONF_AUTHORIZED_NODES):
            menu.append("remove_node")
        menu.append("add_command")
        if options.get(CONF_COMMANDS):
            menu.append("remove_command")
        if options.get(CONF_AUTHORIZED_NODES):
            menu.append("add_alert")
        if options.get(CONF_ALERTS):
            menu.append("remove_alert")
        menu.append("settings")
        return self.async_show_menu(step_id="init", menu_options=menu)

    async def async_step_add_node(self, user_input: dict[str, Any] | None = None):
        """Add an authorized MeshCore node."""
        errors: dict[str, str] = {}
        if user_input is not None:
            key = (
                user_input.get("public_key") or user_input.get("known_node") or ""
            ).strip()
            key = key.lower()
            if not KEY_RE.fullmatch(key):
                errors["base"] = "invalid_public_key"
            elif any(
                node["key"][:12] == key[:12]
                for node in self.config_entry.options.get(CONF_AUTHORIZED_NODES, [])
            ):
                errors["base"] = "node_exists"
            else:
                options = _copy_options(self.config_entry)
                options[CONF_AUTHORIZED_NODES].append(
                    {"name": user_input["name"].strip(), "key": key}
                )
                return self.async_create_entry(data=options)

        known = self._known_nodes()
        known_options = [selector.SelectOptionDict(value="", label="Enter manually")]
        known_options.extend(
            selector.SelectOptionDict(value=key, label=label)
            for key, label in known.items()
        )
        return self.async_show_form(
            step_id="add_node",
            data_schema=vol.Schema(
                {
                    vol.Required("name"): selector.TextSelector(),
                    vol.Optional("known_node", default=""): selector.SelectSelector(
                        selector.SelectSelectorConfig(options=known_options)
                    ),
                    vol.Optional("public_key", default=""): selector.TextSelector(),
                }
            ),
            errors=errors,
        )

    async def async_step_remove_node(self, user_input: dict[str, Any] | None = None):
        """Remove authorized nodes and their alert recipients."""
        nodes = self.config_entry.options.get(CONF_AUTHORIZED_NODES, [])
        if user_input is not None:
            removed = set(user_input["nodes"])
            options = _copy_options(self.config_entry)
            options[CONF_AUTHORIZED_NODES] = [
                node
                for node in options[CONF_AUTHORIZED_NODES]
                if node["key"] not in removed
            ]
            for alert in options[CONF_ALERTS]:
                alert["recipients"] = [
                    key for key in alert.get("recipients", []) if key not in removed
                ]
            return self.async_create_entry(data=options)
        return self._remove_form(
            "remove_node", "nodes", [(n["key"], n["name"]) for n in nodes]
        )

    async def async_step_add_command(self, user_input: dict[str, Any] | None = None):
        """Add a command or entity group."""
        errors: dict[str, str] = {}
        if user_input is not None:
            command = " ".join(user_input["command"].lower().split())
            existing = self.config_entry.options.get(CONF_COMMANDS, [])
            if not COMMAND_RE.fullmatch(command) or command.split(" ", 1)[0] in (
                "help",
                "hjelp",
                "status",
            ):
                errors["base"] = "invalid_command"
            elif any(item["command"] == command for item in existing):
                errors["base"] = "command_exists"
            else:
                options = _copy_options(self.config_entry)
                options[CONF_COMMANDS].append(
                    {
                        "id": uuid.uuid4().hex,
                        "name": user_input["name"].strip(),
                        "command": command,
                        "entities": user_input["entities"],
                        "actions": user_input["actions"],
                    }
                )
                return self.async_create_entry(data=options)
        return self.async_show_form(
            step_id="add_command",
            data_schema=vol.Schema(
                {
                    vol.Required("name"): selector.TextSelector(),
                    vol.Required("command"): selector.TextSelector(),
                    vol.Required("entities"): selector.EntitySelector(
                        selector.EntitySelectorConfig(multiple=True)
                    ),
                    vol.Required(
                        "actions", default=["on", "off", "toggle"]
                    ): selector.SelectSelector(
                        selector.SelectSelectorConfig(
                            options=["on", "off", "toggle"],
                            multiple=True,
                            translation_key="actions",
                        )
                    ),
                }
            ),
            errors=errors,
        )

    async def async_step_remove_command(self, user_input: dict[str, Any] | None = None):
        """Remove commands."""
        commands = self.config_entry.options.get(CONF_COMMANDS, [])
        if user_input is not None:
            removed = set(user_input["commands"])
            options = _copy_options(self.config_entry)
            options[CONF_COMMANDS] = [
                item for item in options[CONF_COMMANDS] if item["id"] not in removed
            ]
            return self.async_create_entry(data=options)
        return self._remove_form(
            "remove_command",
            "commands",
            [(item["id"], f"!{item['command']} — {item['name']}") for item in commands],
        )

    async def async_step_add_alert(self, user_input: dict[str, Any] | None = None):
        """Add a state or numeric threshold alert."""
        errors: dict[str, str] = {}
        nodes = self.config_entry.options.get(CONF_AUTHORIZED_NODES, [])
        if user_input is not None:
            if user_input["condition"] in ("above", "below"):
                try:
                    float(user_input["value"])
                except ValueError:
                    errors["base"] = "invalid_alert_value"
            if not errors:
                options = _copy_options(self.config_entry)
                options[CONF_ALERTS].append(
                    {
                        "id": uuid.uuid4().hex,
                        "name": user_input["name"].strip(),
                        "entity_id": user_input["entity_id"],
                        "condition": user_input["condition"],
                        "value": user_input["value"].strip(),
                        "recipients": user_input["recipients"],
                        "cooldown": user_input["cooldown"],
                    }
                )
                return self.async_create_entry(data=options)
        return self.async_show_form(
            step_id="add_alert",
            data_schema=vol.Schema(
                {
                    vol.Required("name"): selector.TextSelector(),
                    vol.Required("entity_id"): selector.EntitySelector(),
                    vol.Required("condition", default="above"): selector.SelectSelector(
                        selector.SelectSelectorConfig(
                            options=["above", "below", "state"],
                            translation_key="condition",
                        )
                    ),
                    vol.Required("value"): selector.TextSelector(),
                    vol.Required("recipients"): selector.SelectSelector(
                        selector.SelectSelectorConfig(
                            options=[
                                selector.SelectOptionDict(
                                    value=n["key"], label=n["name"]
                                )
                                for n in nodes
                            ],
                            multiple=True,
                        )
                    ),
                    vol.Required(
                        "cooldown", default=DEFAULT_COOLDOWN
                    ): selector.NumberSelector(
                        selector.NumberSelectorConfig(
                            min=0,
                            max=86400,
                            mode=selector.NumberSelectorMode.BOX,
                            unit_of_measurement="s",
                        )
                    ),
                }
            ),
            errors=errors,
            description_placeholders={"node_count": str(len(nodes))},
        )

    async def async_step_remove_alert(self, user_input: dict[str, Any] | None = None):
        """Remove alerts."""
        alerts = self.config_entry.options.get(CONF_ALERTS, [])
        if user_input is not None:
            removed = set(user_input["alerts"])
            options = _copy_options(self.config_entry)
            options[CONF_ALERTS] = [
                item for item in options[CONF_ALERTS] if item["id"] not in removed
            ]
            return self.async_create_entry(data=options)
        return self._remove_form(
            "remove_alert", "alerts", [(item["id"], item["name"]) for item in alerts]
        )

    async def async_step_settings(self, user_input: dict[str, Any] | None = None):
        """Change general settings."""
        if user_input is not None:
            options = _copy_options(self.config_entry)
            options[CONF_LANGUAGE] = user_input[CONF_LANGUAGE]
            return self.async_create_entry(data=options)
        return self.async_show_form(
            step_id="settings",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_LANGUAGE,
                        default=self.config_entry.options.get(
                            CONF_LANGUAGE, DEFAULT_LANGUAGE
                        ),
                    ): selector.SelectSelector(
                        selector.SelectSelectorConfig(
                            options=[
                                selector.SelectOptionDict(value="en", label="English"),
                                selector.SelectOptionDict(
                                    value="nb", label="Norsk bokmål"
                                ),
                            ]
                        )
                    )
                }
            ),
        )

    def _known_nodes(self) -> dict[str, str]:
        """Find MeshCore contacts exposed as conversation entities."""
        nodes: dict[str, str] = {}
        for state in self.hass.states.async_all("binary_sensor"):
            key = str(state.attributes.get("public_key", "")).lower()
            if KEY_RE.fullmatch(key):
                nodes[key] = state.attributes.get("friendly_name", key)
        return nodes

    def _remove_form(self, step_id: str, field: str, choices: list[tuple[str, str]]):
        return self.async_show_form(
            step_id=step_id,
            data_schema=vol.Schema(
                {
                    vol.Required(field): selector.SelectSelector(
                        selector.SelectSelectorConfig(
                            options=[
                                selector.SelectOptionDict(value=value, label=label)
                                for value, label in choices
                            ],
                            multiple=True,
                        )
                    )
                }
            ),
        )


def _copy_options(entry: config_entries.ConfigEntry) -> dict[str, Any]:
    """Copy nested option values before mutation."""
    return {
        CONF_LANGUAGE: entry.options.get(
            CONF_LANGUAGE, entry.data.get(CONF_LANGUAGE, DEFAULT_LANGUAGE)
        ),
        CONF_AUTHORIZED_NODES: [
            dict(item) for item in entry.options.get(CONF_AUTHORIZED_NODES, [])
        ],
        CONF_COMMANDS: [dict(item) for item in entry.options.get(CONF_COMMANDS, [])],
        CONF_ALERTS: [
            {**item, "recipients": list(item.get("recipients", []))}
            for item in entry.options.get(CONF_ALERTS, [])
        ],
    }
