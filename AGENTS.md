# Agent instructions

MeshCore Control is a Home Assistant custom integration distributed through
HACS/Marketplace. It lets explicitly authorized MeshCore companions query and
control Home Assistant with short direct messages, and sends concise replies
and configured alerts back over MeshCore.

Read [docs/PROJECT.md](docs/PROJECT.md) before changing behavior. It is the
source of truth for the product intent, current architecture, security model,
and planned scope. Keep it aligned when a design decision changes.

## Development rules

- Preserve the authorization boundary: only configured public-key prefixes may
  execute commands. Ignore outgoing and non-direct MeshCore events.
- Keep replies short enough for `MAX_MESSAGE_BYTES`; radio airtime is scarce.
- Prefer Home Assistant config/options flows and selectors over YAML.
- Keep user-facing strings translatable. English is the source language and
  Norwegian Bokmål is supported in `translations/nb.json`.
- Treat Home Assistant restart and similarly privileged operations as out of
  scope unless they receive a separate, explicit security design.
- Do not add package requirements already supplied by Home Assistant.
- When changing Python, run Ruff and the available Home Assistant/HACS
  validations. Add focused tests for behavior changes when practical.
- Do not commit local caches, virtual environments, credentials, Home
  Assistant configuration, or agent runtime state.

## Important paths

- `custom_components/meshcore_control/runtime.py`: command, reply, alert, and
  authorization engine.
- `custom_components/meshcore_control/config_flow.py`: setup and options UI.
- `custom_components/meshcore_control/frontend/`: admin-only sidebar panel.
- `custom_components/meshcore_control/translations/`: localized UI strings.
- `README.md`: end-user installation and usage documentation.
- `docs/PROJECT.md`: product and architecture context for maintainers.
