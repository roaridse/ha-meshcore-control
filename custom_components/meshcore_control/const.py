"""Constants for MeshCore Control."""

from __future__ import annotations

DOMAIN = "meshcore_control"
PLATFORMS = ["sensor"]

CONF_MESHCORE_ENTRY_ID = "meshcore_entry_id"
CONF_LANGUAGE = "language"
CONF_AUTHORIZED_NODES = "authorized_nodes"
CONF_COMMANDS = "commands"
CONF_ALERTS = "alerts"

EVENT_MESHCORE_MESSAGE = "meshcore_message"
SERVICE_SEND_MESSAGE = "send_message"

DEFAULT_LANGUAGE = "en"
DEFAULT_COOLDOWN = 300
ALERT_STARTUP_GRACE_SECONDS = 60
MAX_MESSAGE_BYTES = 150

SIGNAL_ACTIVITY = f"{DOMAIN}_activity"
