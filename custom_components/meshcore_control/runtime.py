"""Runtime command and alert engine for MeshCore Control."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    EVENT_HOMEASSISTANT_STARTED,
    EVENT_STATE_CHANGED,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
)
from homeassistant.core import Event, HomeAssistant, State, callback
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.storage import Store
from homeassistant.helpers.event import async_call_later
from homeassistant.util import dt as dt_util

from .const import (
    ALERT_STARTUP_GRACE_SECONDS,
    CONF_ALERTS,
    CONF_AUTHORIZED_NODES,
    CONF_COMMANDS,
    CONF_LANGUAGE,
    CONF_MESHCORE_ENTRY_ID,
    DEFAULT_LANGUAGE,
    DOMAIN,
    EVENT_MESHCORE_MESSAGE,
    MAX_MESSAGE_BYTES,
    SERVICE_SEND_MESSAGE,
    SIGNAL_ACTIVITY,
)

_LOGGER = logging.getLogger(__name__)

TEXT = {
    "en": {
        "unauthorized": "Access denied.",
        "unknown": "Unknown command. Send !help.",
        "help": "Commands: {commands}. Status: !status <target>. Use !help <topic>.",
        "help_empty": "No status targets have been configured.",
        "help_topic": "{topic}: {commands}",
        "help_topic_empty": "No commands found for {topic}.",
        "status_help": "Usage: !status <target>.",
        "status_unknown": "Unknown status target: {target}. Send !help.",
        "bad_action": "Valid actions for {name}: {actions}.",
        "done": "Done. {status}",
        "not_confirmed": "Sent, but the new state was not confirmed. {status}",
        "failed": "The command failed: {error}",
        "alert": "Alert: {name} is {value}.",
        "on": "on",
        "off": "off",
        "unavailable": "unavailable",
        "unknown_state": "unknown",
    },
    "nb": {
        "unauthorized": "Ingen tilgang.",
        "unknown": "Ukjent kommando. Send !hjelp.",
        "help": "Kommandoer: {commands}. Status: !status <mål>. Bruk !hjelp <tema>.",
        "help_empty": "Ingen statusmål er konfigurert.",
        "help_topic": "{topic}: {commands}",
        "help_topic_empty": "Fant ingen kommandoer for {topic}.",
        "status_help": "Bruk: !status <mål>.",
        "status_unknown": "Ukjent statusmål: {target}. Send !hjelp.",
        "bad_action": "Gyldige handlinger for {name}: {actions}.",
        "done": "Utført. {status}",
        "not_confirmed": "Sendt, men ny tilstand ble ikke bekreftet. {status}",
        "failed": "Kommandoen feilet: {error}",
        "alert": "Varsel: {name} er {value}.",
        "on": "på",
        "off": "av",
        "unavailable": "utilgjengelig",
        "unknown_state": "ukjent",
    },
}


class MeshCoreControlRuntime:
    """Handle MeshCore messages and Home Assistant state alerts."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.options = entry.options
        self.language = self.options.get(
            CONF_LANGUAGE, entry.data.get(CONF_LANGUAGE, DEFAULT_LANGUAGE)
        )
        self._unsubscribers: list[Any] = []
        self._alert_active: dict[str, bool] = {}
        self._alert_last_sent: dict[str, datetime] = {}
        self._alerts_ready = False
        self._command_lock = asyncio.Lock()
        self.last_activity: dict[str, Any] | None = None
        self._store: Store[dict[str, Any]] = Store(
            hass, 1, f"{DOMAIN}.{entry.entry_id}"
        )

    async def async_start(self) -> None:
        """Start listeners."""
        self.last_activity = await self._store.async_load()
        self._unsubscribers.append(
            self.hass.bus.async_listen(EVENT_MESHCORE_MESSAGE, self._message_received)
        )
        self._unsubscribers.append(
            self.hass.bus.async_listen(EVENT_STATE_CHANGED, self._state_changed)
        )
        if self.hass.is_running:
            self._begin_alert_warmup()
        else:
            self._unsubscribers.append(
                self.hass.bus.async_listen_once(
                    EVENT_HOMEASSISTANT_STARTED, self._home_assistant_started
                )
            )

    async def async_stop(self) -> None:
        """Stop listeners."""
        for unsubscribe in self._unsubscribers:
            unsubscribe()
        self._unsubscribers.clear()

    @callback
    def _message_received(self, event: Event) -> None:
        data = event.data
        if data.get("outgoing", False) or data.get("message_type") != "direct":
            return
        meshcore_entry_id = self.entry.data.get(CONF_MESHCORE_ENTRY_ID)
        if meshcore_entry_id and data.get("entry_id") != meshcore_entry_id:
            return
        message = str(data.get("message", "")).strip()
        sender = str(data.get("pubkey_prefix", "")).lower()
        if not message.startswith("!") or not sender:
            return
        self.hass.async_create_task(self._async_handle_message(sender, message))

    async def _async_handle_message(self, sender: str, message: str) -> None:
        async with self._command_lock:
            node = self._authorized_node(sender)
            if node is None:
                _LOGGER.warning(
                    "Rejected MeshCore command from unauthorized key %s", sender
                )
                return

            body = " ".join(message[1:].lower().split())
            if body in ("help", "hjelp"):
                response = self._help()
                self._record_activity(node, message, "help")
                await self._async_reply(sender, response)
                return
            if body.startswith("help ") or body.startswith("hjelp "):
                response = self._help(body.split(" ", 1)[1])
                self._record_activity(node, message, "help")
                await self._async_reply(sender, response)
                return
            if body == "status":
                self._record_activity(node, message, "status_help")
                await self._async_reply(sender, self._text("status_help"))
                return
            if body.startswith("status "):
                target = body.split(" ", 1)[1]
                command = self._find_command(target)
                if command is None:
                    response = self._text("status_unknown", target=target)
                    result = "unknown"
                else:
                    response = self._status(command["entities"])
                    result = "status"
                self._record_activity(node, message, result)
                await self._async_reply(sender, response)
                return

            command, action = self._match_command(body)
            if command is None:
                self._record_activity(node, message, "unknown")
                await self._async_reply(sender, self._text("unknown"))
                return

            if action is None:
                response = self._status(command["entities"])
                result = "status"
            elif action not in command.get("actions", []):
                response = self._text(
                    "bad_action",
                    name=command["name"],
                    actions=", ".join(command.get("actions", [])) or "status",
                )
                result = "rejected"
            else:
                try:
                    expected = self._expected_states(command["entities"], action)
                    await self.hass.services.async_call(
                        "homeassistant",
                        {"on": "turn_on", "off": "turn_off", "toggle": "toggle"}[
                            action
                        ],
                        {"entity_id": command["entities"]},
                        blocking=True,
                    )
                    confirmed = await self._async_wait_for_states(expected)
                    response = self._text(
                        "done" if confirmed else "not_confirmed",
                        status=self._status(command["entities"]),
                    )
                    result = action
                except Exception as err:  # Home Assistant service errors vary by domain
                    _LOGGER.exception(
                        "Could not execute MeshCore command %s", command["command"]
                    )
                    response = self._text("failed", error=str(err))
                    result = "failed"

            self._record_activity(node, message, result)
            await self._async_reply(sender, response)

    def _match_command(self, body: str) -> tuple[dict[str, Any] | None, str | None]:
        for command in sorted(
            self.options.get(CONF_COMMANDS, []),
            key=lambda item: len(item["command"]),
            reverse=True,
        ):
            alias = command["command"].lower()
            if body == alias:
                return command, None
            if body.startswith(f"{alias} "):
                remainder = body[len(alias) + 1 :].strip()
                return command, remainder
        return None, None

    def _find_command(self, target: str) -> dict[str, Any] | None:
        """Find a configured command by its complete command phrase."""
        return next(
            (
                command
                for command in self.options.get(CONF_COMMANDS, [])
                if command["command"].lower() == target
            ),
            None,
        )

    def _help(self, topic: str | None = None) -> str:
        commands = self.options.get(CONF_COMMANDS, [])
        if topic:
            if topic == "status":
                return self._text("status_help")
            matches = [
                item["command"]
                for item in commands
                if item["command"].startswith(topic)
            ]
            if not matches:
                return self._text("help_topic_empty", topic=topic)
            return self._text(
                "help_topic", topic=topic, commands=", ".join(f"!{x}" for x in matches)
            )
        if not commands:
            return self._text("help_empty")
        return self._text(
            "help", commands=", ".join(f"!{x['command']}" for x in commands)
        )

    def _status(self, entity_ids: list[str]) -> str:
        values = []
        for entity_id in entity_ids:
            state = self.hass.states.get(entity_id)
            if state is None:
                values.append(f"{entity_id}: {self._text('unavailable')}")
                continue
            name = state.attributes.get("friendly_name", entity_id)
            value = self._translated_state(state)
            unit = state.attributes.get("unit_of_measurement")
            values.append(f"{name}: {value}{unit or ''}")
        return "; ".join(values)

    def _expected_states(self, entity_ids: list[str], action: str) -> dict[str, str]:
        """Build confirmable expected states for binary entities."""
        expected: dict[str, str] = {}
        for entity_id in entity_ids:
            state = self.hass.states.get(entity_id)
            if state is None or state.state not in ("on", "off"):
                continue
            if action == "toggle":
                expected[entity_id] = "off" if state.state == "on" else "on"
            else:
                expected[entity_id] = action
        return expected

    async def _async_wait_for_states(self, expected: dict[str, str]) -> bool:
        """Wait briefly for Home Assistant to report requested binary states."""
        if not expected:
            await asyncio.sleep(0.5)
            return True
        for _ in range(10):
            if all(
                (state := self.hass.states.get(entity_id)) is not None
                and state.state == wanted
                for entity_id, wanted in expected.items()
            ):
                return True
            await asyncio.sleep(0.5)
        return False

    def _translated_state(self, state: State) -> str:
        if state.state == "on":
            return self._text("on")
        if state.state == "off":
            return self._text("off")
        if state.state == STATE_UNAVAILABLE:
            return self._text("unavailable")
        if state.state == STATE_UNKNOWN:
            return self._text("unknown_state")
        return state.state

    @callback
    def _state_changed(self, event: Event) -> None:
        entity_id = event.data.get("entity_id")
        new_state = event.data.get("new_state")
        if new_state is None:
            return
        for alert in self.options.get(CONF_ALERTS, []):
            if alert["entity_id"] == entity_id:
                self.hass.async_create_task(
                    self._async_evaluate_alert(alert, new_state)
                )

    @callback
    def _home_assistant_started(self, _event: Event) -> None:
        """Start the alert warmup after Home Assistant finishes starting."""
        self._begin_alert_warmup()

    @callback
    def _begin_alert_warmup(self) -> None:
        """Establish alert state without transmitting during startup."""
        self._baseline_alerts()
        self._unsubscribers.append(
            async_call_later(
                self.hass,
                ALERT_STARTUP_GRACE_SECONDS,
                self._finish_alert_warmup,
            )
        )

    @callback
    def _finish_alert_warmup(self, _now: datetime) -> None:
        """Refresh the baseline and enable alert transmissions."""
        self._baseline_alerts()
        self._alerts_ready = True

    @callback
    def _baseline_alerts(self) -> None:
        """Record current conditions as a baseline without sending alerts."""
        now = dt_util.utcnow()
        for alert in self.options.get(CONF_ALERTS, []):
            state = self.hass.states.get(alert["entity_id"])
            matches = state is not None and self._alert_matches(alert, state)
            self._alert_active[alert["id"]] = matches
            if matches:
                self._alert_last_sent[alert["id"]] = now

    async def _async_evaluate_alert(self, alert: dict[str, Any], state: State) -> None:
        alert_id = alert["id"]
        matches = self._alert_matches(alert, state)

        was_active = self._alert_active.get(alert_id, False)
        self._alert_active[alert_id] = matches
        if not self._alerts_ready:
            return
        if not matches:
            return
        now = dt_util.utcnow()
        cooldown = timedelta(seconds=int(alert.get("cooldown", 300)))
        last_sent = self._alert_last_sent.get(alert_id)
        if was_active and last_sent and now - last_sent < cooldown:
            return
        self._alert_last_sent[alert_id] = now
        message = self._text(
            "alert",
            name=alert["name"],
            value=f"{self._translated_state(state)}{state.attributes.get('unit_of_measurement', '')}",
        )
        node_map = {
            node["key"]: node for node in self.options.get(CONF_AUTHORIZED_NODES, [])
        }
        for key in alert.get("recipients", []):
            if key in node_map:
                await self._async_reply(key, message)
        self._record_activity({"name": "System", "key": "-"}, alert["name"], "alert")

    @staticmethod
    def _alert_matches(alert: dict[str, Any], state: State) -> bool:
        """Return whether a state matches an alert condition."""
        condition = alert["condition"]
        if condition == "state":
            return state.state.lower() == str(alert.get("value", "")).lower()
        try:
            current = float(state.state)
            threshold = float(alert["value"])
        except (TypeError, ValueError):
            return False
        return current > threshold if condition == "above" else current < threshold

    def _authorized_node(self, sender: str) -> dict[str, str] | None:
        sender_key = sender.lower()[:12]
        for node in self.options.get(CONF_AUTHORIZED_NODES, []):
            if node["key"].lower()[:12] == sender_key:
                return node
        return None

    async def _async_reply(self, recipient: str, message: str) -> None:
        data: dict[str, Any] = {
            "pubkey_prefix": recipient,
            "message": _truncate_utf8(message, MAX_MESSAGE_BYTES),
        }
        if meshcore_entry_id := self.entry.data.get(CONF_MESHCORE_ENTRY_ID):
            data["entry_id"] = meshcore_entry_id
        try:
            await self.hass.services.async_call(
                "meshcore", SERVICE_SEND_MESSAGE, data, blocking=True
            )
        except Exception:
            _LOGGER.exception("Could not send MeshCore reply to %s", recipient)

    def _record_activity(self, node: dict[str, str], command: str, result: str) -> None:
        self.last_activity = {
            "time": dt_util.utcnow().isoformat(),
            "node": node["name"],
            "key": node["key"],
            "command": command,
            "result": result,
        }
        async_dispatcher_send(
            self.hass, f"{SIGNAL_ACTIVITY}_{self.entry.entry_id}", self.last_activity
        )
        self.hass.async_create_task(self._store.async_save(self.last_activity))

    def _text(self, key: str, **values: str) -> str:
        return TEXT.get(self.language, TEXT[DEFAULT_LANGUAGE])[key].format(**values)


def _truncate_utf8(value: str, limit: int) -> str:
    """Safely truncate a message by UTF-8 byte length."""
    encoded = value.encode("utf-8")
    if len(encoded) <= limit:
        return value
    suffix = "…".encode()
    return encoded[: limit - len(suffix)].decode("utf-8", "ignore") + "…"
