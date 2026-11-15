# MeshCore Control: product and architecture

## Purpose

MeshCore Control makes a MeshCore companion a deliberately limited remote for
Home Assistant when ordinary network access is unavailable. An authorized user
sends readable direct messages such as:

```text
!light downstairs
!light downstairs on
!light all off
!status light downstairs
!help
```

The integration executes only preconfigured operations and replies with a
short confirmation or current state. It also sends configured state or numeric
threshold alerts to selected companions.

This integration builds on the separate `meshcore` Home Assistant integration,
which owns the radio connection, emits `meshcore_message` events, and provides
the `meshcore.send_message` action.

## Product principles

1. **Allowlist first.** A sender must match a configured public-key prefix.
   Unknown senders receive no radio reply, avoiding information disclosure and
   unnecessary airtime.
2. **Explicit capabilities.** Users expose named commands and entity groups;
   the radio interface is not a general Home Assistant service-call API.
3. **Readable over radio.** Commands and replies are human-readable, concise,
   case-insensitive, and tolerant of repeated spaces.
4. **Confirm outcomes.** A control reply reports the resulting entity state or
   says that Home Assistant could not confirm it within the timeout.
5. **UI configuration.** Setup belongs in Home Assistant config/options flows,
   with an admin-only overview panel. YAML is not the primary interface.
6. **Bilingual by design.** English is the source language; Norwegian Bokmål
   is maintained alongside it. Additional translations are welcome.

## Current architecture

- `config_flow.py` creates one config entry tied to a configured MeshCore entry
  and manages authorized nodes, commands/groups, alerts, and reply language.
- `runtime.py` listens for incoming direct-message events and Home Assistant
  state changes. It validates the sender, parses commands, calls standard
  `homeassistant.turn_on`, `turn_off`, or `toggle` actions, sends replies, and
  evaluates alerts.
- `sensor.py` exposes the most recent command or alert as the diagnostic
  `sensor.meshcore_control_last_activity` entity.
- `__init__.py` manages lifecycle, admin-only WebSocket overview and validated
  update endpoints, and the sidebar panel implemented in
  `frontend/meshcore-control-panel.js`.
- Config-entry options hold user configuration. Home Assistant `Store` keeps
  the latest activity across restarts.

The sidebar panel is the primary day-to-day administration surface. It shows
authorized nodes, commands, alerts, reply language, and recent activity in one
place. Administrators can create, edit, and remove each configured item without
recreating it through separate add/remove flows. Updates are validated by the
integration backend before config-entry options are changed; the browser is
never trusted to enforce the authorization or command model.

Radio replies are truncated to the UTF-8 byte limit in `MAX_MESSAGE_BYTES`.
The runtime ignores outgoing events, channel messages, and events belonging to
a different MeshCore config entry.

## Command model

A configured command contains a display name, a normalized phrase, one or more
entity IDs, and allowed actions (`on`, `off`, `toggle`). Sending the phrase
without an action returns status. `!status <complete phrase>` is an explicit
equivalent. `!help` lists configured commands and `!help <topic>` filters them.

Examples of groups are simply commands with multiple entity IDs. This keeps the
radio grammar identical for individual entities and groups.

## Alerts

An alert selects one entity, an `above`, `below`, or exact-state condition,
one or more authorized recipients, and a cooldown. It fires when the condition
becomes true; the cooldown prevents repeated transmissions while updates keep
arriving. On Home Assistant startup or integration reload, alert delivery has a
60-second warm-up. State changes update the internal baseline during that time
but do not transmit, preventing restored or transient startup values from being
treated as new alert transitions.

## Security boundaries

- Public-key prefixes are credentials and must never appear in logs beyond the
  minimum needed to diagnose a rejected command.
- Only direct, incoming messages may trigger command execution.
- Only configured entity groups and allowed actions are exposed.
- Home Assistant restart, arbitrary actions, templates, and shell commands are
  intentionally not exposed. A future privileged command needs stronger
  safeguards, a clear threat model, and an explicit opt-in design.
- The sidebar and overview WebSocket endpoint require a Home Assistant admin.

## Near-term direction

- Add automated tests around authorization, parsing, UTF-8 truncation, command
  confirmation, alert transitions, and cooldowns.
- Improve activity history beyond the single latest event if it can remain
  lightweight and privacy-conscious.
- Keep compatibility aligned with supported Home Assistant and MeshCore
  releases, and document any breaking migration.

The README describes released user-visible behavior. This document describes
why the project exists and how its pieces fit together; update both when their
respective truths change.
