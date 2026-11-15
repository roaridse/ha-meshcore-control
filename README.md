# MeshCore Control for Home Assistant

MeshCore Control lets authorized MeshCore companion nodes control and query Home Assistant using short, readable direct messages. It builds on the official [MeshCore integration for Home Assistant](https://github.com/meshcore-dev/meshcore-ha), while keeping command configuration inside the Home Assistant UI.

Examples:

```text
!light downstairs
!light downstairs on
!light all off
!status light downstairs
!help
!help light
```

The integration replies with a concise status after every accepted command. It can also send alerts when an entity enters a chosen state or a numeric sensor crosses a threshold.

## Features

- Authorize individual MeshCore nodes by public key prefix.
- Select known contacts exposed by MeshCore or enter a key manually.
- Create commands for one entity or a group of entities.
- Control lights, switches, covers, fans, media players, and other entities that support Home Assistant's standard turn-on, turn-off, or toggle actions.
- Query status by sending a command without an action or with `!status <target>`.
- Receive state and numeric threshold alerts on one or more authorized nodes.
- Discover available commands with `!help` / `!hjelp`.
- English and Norwegian Bokmål UI and radio replies.
- Admin-only sidebar panel for viewing, creating, editing, and removing nodes,
  commands, and alerts, plus reply-language settings and latest activity.
- A `sensor.meshcore_control_last_activity` entity for dashboards and automations.

## Requirements

- Home Assistant 2025.6.0 or newer.
- HACS, for the recommended installation method.
- The [MeshCore integration](https://github.com/meshcore-dev/meshcore-ha) installed, configured, and connected to a companion radio.
- Each remote companion must be known to the radio connected to Home Assistant so that direct replies can be routed.

## Installation with HACS

Until this repository is included in the default HACS catalog:

1. Install and configure the official MeshCore integration.
2. Open HACS in Home Assistant.
3. Open the three-dot menu and choose **Custom repositories**.
4. Add this repository URL and select **Integration** as the category.
5. Search for **MeshCore Control** and download it.
6. Restart Home Assistant.
7. Go to **Settings → Devices & services → Add integration** and select **MeshCore Control**.
8. Choose the MeshCore connection and the language used in radio replies.

For a manual installation, copy `custom_components/meshcore_control` into the `custom_components` directory under your Home Assistant configuration directory, restart Home Assistant, and continue at step 7.

## Configuration

Open **MeshCore Control** in the Home Assistant sidebar. The administration
panel gives an overview of nodes, commands, alerts, reply language, and the
latest activity. Use **Add**, the pencil button, or the delete button to manage
an item in place. The integration page remains available as a fallback for the
original setup flow.

### 1. Authorize nodes

Add a name and select a known MeshCore contact, or enter at least the first 12 hexadecimal characters of its public key. Incoming commands are accepted only when their public key prefix matches this list.

### 2. Create commands and groups

Each command has:

- A display name.
- A command phrase without the leading `!`, for example `light downstairs`.
- One or more Home Assistant entities.
- The allowed actions: `on`, `off`, and/or `toggle`.

Sending only the command returns the current state. Adding an action calls the corresponding standard Home Assistant action and then returns the updated states.

For example, configure `light downstairs` with three light entities:

```text
!light downstairs          → Downstairs hall: off; Kitchen: on; Living room: on
!status light downstairs   → Downstairs hall: off; Kitchen: on; Living room: on
!light downstairs off      → Done. Downstairs hall: off; Kitchen: off; Living room: off
```

Command matching is case-insensitive and repeated spaces are ignored.
The target after `!status` must be the complete configured command phrase.

### 3. Create alerts

An alert contains an entity, a condition, a value, recipients, and a cooldown:

- **Above / below** compares numeric sensor states, such as a temperature above `30`.
- **Equals state** compares text states, such as a switch being `on`.

The alert is sent when the condition becomes true. The cooldown suppresses duplicates caused by further state updates while the condition remains true.

After Home Assistant starts, alert delivery waits 60 seconds while restored and
initial sensor values settle. The value at the end of this warm-up is treated
as the baseline, so a restored state is not mistaken for a new threshold
crossing.

## Help commands

`!help` and `!hjelp` return the configured commands. A topic filters the list by its beginning:

```text
!help light
!help status
```

Radio replies are capped at 150 UTF-8 bytes to stay below MeshCore's message-size limit. Long help or group-status replies are therefore shortened.

## Security and behavior

- Only direct messages are processed; channel messages are ignored.
- Outgoing MeshCore events are ignored, preventing reply loops.
- Events from other configured MeshCore connections are ignored.
- Unauthorized commands are silently ignored and recorded in the Home Assistant log, avoiding unnecessary radio traffic and information disclosure.
- Public key prefixes are security credentials. Use at least the documented 12-character prefix and remove lost or retired companion nodes immediately.
- This release intentionally does not expose Home Assistant restart as a radio command. Restart requires a stronger, explicit safeguard than ordinary entity control.
- MeshCore confirms that the companion accepted an outgoing message; that does not guarantee end-to-end delivery.

## Troubleshooting

If commands receive no reply:

1. Confirm the message is a direct message and begins with `!`.
2. Check that the sender's public key prefix is authorized.
3. Confirm that the selected MeshCore connection is online.
4. Verify that the sender is present as a contact on the Home Assistant companion.
5. Check **Settings → System → Logs** for `meshcore_control` messages.
6. Check MeshCore's traffic policy and message budget.

If a known contact is not listed in the authorization form, exchange at least one direct message so MeshCore creates its conversation entity, or enter its public key prefix manually.

## Development

The integration is intentionally self-contained and has no Python package dependencies beyond Home Assistant and MeshCore. Contributions and additional translations are welcome.

## License

MIT
