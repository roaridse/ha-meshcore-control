class MeshCoreControlPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this.shadowRoot.addEventListener("click", (event) => this._handleClick(event));
    this._loaded = false;
    this._entityDraft = [];
  }

  set hass(hass) {
    this._hass = hass;
    if (!this._loaded) {
      this._loaded = true;
      this._load();
    }
  }

  set panel(panel) { this._panel = panel; }

  async _load() {
    const t = this._translations();
    this.shadowRoot.innerHTML = `<style>${this._styles()}</style><div class="loading">${t.loading}</div>`;
    try {
      this._data = await this._hass.callWS({ type: "meshcore_control/overview" });
      this._render();
    } catch (error) {
      this.shadowRoot.innerHTML = `<style>${this._styles()}</style><div class="error-page"><h2>${t.loadError}</h2><p>${this._escape(error.message || error)}</p><button class="primary" id="retry">${t.retry}</button></div>`;
      this.shadowRoot.querySelector("#retry")?.addEventListener("click", () => this._load());
    }
  }

  _render() {
    const t = this._translations();
    const entries = this._data.entries || [];
    const content = entries.map((entry) => this._entry(entry, t)).join("") || `<main><div class="empty-page"><h1>MeshCore Control</h1><p>${t.noEntry}</p></div></main>`;
    this.shadowRoot.innerHTML = `<style>${this._styles()}</style>${content}<div id="dialog-root"></div><div id="toast" role="status"></div>`;
  }

  _entry(entry, t) {
    const activity = entry.last_activity
      ? `<strong>${this._escape(entry.last_activity.result)}</strong><span>${this._escape(entry.last_activity.node)} · ${this._escape(entry.last_activity.command)}</span><small>${this._escape(new Date(entry.last_activity.time).toLocaleString())}</small>`
      : `<span>${t.noActivity}</span>`;
    return `<main data-entry-id="${this._escape(entry.entry_id)}">
      <header class="hero">
        <div><div class="eyebrow">${t.administration}</div><h1>MeshCore Control</h1><p>${t.subtitle}</p></div>
        <button class="secondary" data-action="integration">${t.integrationPage}</button>
      </header>
      <div class="summary">
        ${this._stat("mdi:account-key", entry.nodes.length, t.nodes)}
        ${this._stat("mdi:message-text", entry.commands.length, t.commands)}
        ${this._stat("mdi:bell-ring", entry.alerts.length, t.alerts)}
        <button class="summary-setting" data-action="edit-settings"><ha-icon icon="mdi:translate"></ha-icon><span><small>${t.replyLanguage}</small><strong>${entry.language === "nb" ? "Norsk bokmål" : "English"}</strong></span><ha-icon icon="mdi:chevron-right"></ha-icon></button>
      </div>
      <section class="activity"><ha-icon icon="mdi:radio-handheld"></ha-icon><div><small>${t.lastActivity}</small>${activity}</div></section>
      <div class="grid">
        ${this._collectionCard("node", t.nodes, t.nodesHelp, entry.nodes, entry, t)}
        ${this._collectionCard("command", t.commands, t.commandsHelp, entry.commands, entry, t)}
        ${this._collectionCard("alert", t.alerts, t.alertsHelp, entry.alerts, entry, t)}
      </div>
    </main>`;
  }

  _stat(icon, value, label) {
    return `<div class="stat"><ha-icon icon="${icon}"></ha-icon><strong>${value}</strong><span>${label}</span></div>`;
  }

  _collectionCard(type, title, help, items, entry, t) {
    const empty = type === "node" ? t.noNodes : type === "command" ? t.noCommands : t.noAlerts;
    return `<section class="card ${type === "node" ? "nodes-card" : ""}">
      <div class="card-head"><div><h2>${title}</h2><p>${help}</p></div><button class="primary compact" data-action="add" data-type="${type}"><ha-icon icon="mdi:plus"></ha-icon>${t.add}</button></div>
      <div class="items">${items.length ? items.map((item) => this._item(type, item, entry, t)).join("") : `<div class="empty"><ha-icon icon="mdi:tray"></ha-icon><span>${empty}</span></div>`}</div>
    </section>`;
  }

  _item(type, item, entry, t) {
    let title;
    let details;
    let id;
    if (type === "node") {
      title = item.name;
      details = `<code>${this._escape(item.key.slice(0, 12))}…</code>`;
      id = item.key;
    } else if (type === "command") {
      title = `!${item.command}`;
      details = `${this._escape(item.name)} · ${item.entities.length} ${item.entities.length === 1 ? t.entityLower : t.entitiesLower}<br><span class="tags">${item.actions.map((action) => `<span>${this._escape(t[action] || action)}</span>`).join("")}</span>`;
      id = item.id;
    } else {
      title = item.name;
      const recipientNames = item.recipients.map((key) => entry.nodes.find((node) => node.key === key)?.name || key.slice(0, 12));
      details = `<code>${this._escape(item.entity_id)}</code><br>${this._escape(t[item.condition] || item.condition)} ${this._escape(item.value)} · ${recipientNames.length} ${recipientNames.length === 1 ? t.recipientLower : t.recipientsLower}`;
      id = item.id;
    }
    return `<article class="item"><div class="item-main"><strong>${this._escape(title)}</strong><div>${details}</div></div><div class="item-actions"><button class="icon" title="${t.edit}" aria-label="${t.edit}" data-action="edit" data-type="${type}" data-id="${this._escape(id)}"><ha-icon icon="mdi:pencil"></ha-icon></button><button class="icon danger" title="${t.delete}" aria-label="${t.delete}" data-action="delete" data-type="${type}" data-id="${this._escape(id)}"><ha-icon icon="mdi:delete-outline"></ha-icon></button></div></article>`;
  }

  _handleClick(event) {
    const button = event.target.closest("button[data-action]");
    if (!button) return;
    const entry = this._currentEntry();
    const { action, type, id } = button.dataset;
    if (action === "integration") {
      history.pushState(null, "", "/config/integrations/integration/meshcore_control");
      window.dispatchEvent(new Event("location-changed"));
    } else if (action === "add") {
      this._openEditor(type, null, entry);
    } else if (action === "edit") {
      const collection = type === "node" ? entry.nodes : type === "command" ? entry.commands : entry.alerts;
      const key = type === "node" ? "key" : "id";
      this._openEditor(type, collection.find((item) => item[key] === id), entry);
    } else if (action === "delete") {
      this._delete(type, id, entry);
    } else if (action === "edit-settings") {
      this._openEditor("settings", { language: entry.language }, entry);
    }
  }

  _currentEntry() { return (this._data.entries || [])[0]; }

  _openEditor(type, item, entry) {
    const t = this._translations();
    const editing = Boolean(item) && type !== "settings";
    this._entityDraft = type === "command" ? [...(item?.entities || [])] : [];
    const titles = {
      node: editing ? t.editNode : t.addNode,
      command: editing ? t.editCommand : t.addCommand,
      alert: editing ? t.editAlert : t.addAlert,
      settings: t.settings,
    };
    const root = this.shadowRoot.querySelector("#dialog-root");
    root.innerHTML = `<div class="backdrop"><div class="dialog" role="dialog" aria-modal="true" aria-labelledby="dialog-title"><div class="dialog-head"><h2 id="dialog-title">${titles[type]}</h2><button class="icon" id="close-dialog" aria-label="${t.close}"><ha-icon icon="mdi:close"></ha-icon></button></div><form id="editor-form">${this._fields(type, item, entry, t)}<div id="form-error" class="form-error" hidden></div><div class="dialog-actions"><button type="button" class="secondary" id="cancel-dialog">${t.cancel}</button><button type="submit" class="primary" id="save-dialog">${t.save}</button></div></form></div></div>`;
    root.querySelector("#close-dialog").addEventListener("click", () => this._closeDialog());
    root.querySelector("#cancel-dialog").addEventListener("click", () => this._closeDialog());
    root.querySelector(".backdrop").addEventListener("click", (event) => { if (event.target.classList.contains("backdrop")) this._closeDialog(); });
    root.querySelector("#editor-form").addEventListener("submit", (event) => this._save(event, type, item, entry));
    if (type === "command") this._setupCommandEntities();
    if (type === "alert") this._setupPicker("#alert-entity", item?.entity_id || "");
    if (type === "node") this._setupKnownNodes();
    root.querySelector("input,select,ha-entity-picker")?.focus();
  }

  _fields(type, item, entry, t) {
    if (type === "node") {
      const authorized = new Set(entry.nodes.map((node) => node.key.slice(0, 12).toLowerCase()));
      const known = (this._data.known_nodes || [])
        .filter((node) => item || !authorized.has(node.key.slice(0, 12).toLowerCase()))
        .map((node) => `<button type="button" class="known-node" data-known-key="${this._escape(node.key.slice(0, 12))}" data-known-name="${this._escape(node.name)}"><strong>${this._escape(node.name)}</strong><code>${this._escape(node.key.slice(0, 12))}</code></button>`).join("");
      const choices = known ? `${this._field(t.knownRemoteNodes, `<div class="known-nodes">${known}</div>`, t.knownRemoteNodesHelp)}<div class="or"><span>${t.orManual}</span></div>` : "";
      return `${choices}${this._field(t.name, `<input name="name" required maxlength="80" value="${this._escape(item?.name || "")}">`)}${this._field(t.publicKey, `<input name="key" id="node-key" required minlength="12" maxlength="64" pattern="[0-9a-fA-F]{12,64}" autocomplete="off" value="${this._escape(item?.key || "")}">`, t.publicKeyHelp)}`;
    }
    if (type === "command") {
      return `${this._field(t.name, `<input name="name" required maxlength="80" value="${this._escape(item?.name || "")}">`)}${this._field(t.command, `<div class="prefixed"><span>!</span><input name="command" required maxlength="48" value="${this._escape(item?.command || "")}"></div>`, t.commandHelp)}${this._field(t.entities, `<div id="entity-chips" class="entity-chips"></div><ha-entity-picker id="command-entity"></ha-entity-picker>`, t.entitiesHelp)}${this._field(t.actions, `<div class="checks">${["on", "off", "toggle"].map((action) => `<label><input type="checkbox" name="actions" value="${action}" ${(item?.actions || ["on", "off", "toggle"]).includes(action) ? "checked" : ""}><span>${t[action]}</span></label>`).join("")}</div>`)}`;
    }
    if (type === "alert") {
      return `${this._field(t.name, `<input name="name" required maxlength="80" value="${this._escape(item?.name || "")}">`)}${this._field(t.entity, `<ha-entity-picker id="alert-entity"></ha-entity-picker>`)}<div class="two-cols">${this._field(t.condition, `<select name="condition">${["above", "below", "state"].map((condition) => `<option value="${condition}" ${item?.condition === condition ? "selected" : ""}>${t[condition]}</option>`).join("")}</select>`)}${this._field(t.value, `<input name="value" required value="${this._escape(item?.value || "")}">`)}</div>${this._field(t.recipients, `<div class="checks vertical">${entry.nodes.map((node) => `<label><input type="checkbox" name="recipients" value="${this._escape(node.key)}" ${(item?.recipients || []).includes(node.key) ? "checked" : ""}><span>${this._escape(node.name)}</span></label>`).join("") || `<p class="warning">${t.needNode}</p>`}</div>`)}${this._field(t.cooldown, `<div class="suffixed"><input name="cooldown" type="number" min="0" max="86400" step="1" required value="${this._escape(item?.cooldown ?? 300)}"><span>${t.seconds}</span></div>`, t.cooldownHelp)}`;
    }
    return this._field(t.replyLanguage, `<select name="language"><option value="en" ${item.language === "en" ? "selected" : ""}>English</option><option value="nb" ${item.language === "nb" ? "selected" : ""}>Norsk bokmål</option></select>`, t.replyLanguageHelp);
  }

  _field(label, control, help = "") {
    return `<label class="field"><span>${label}</span>${control}${help ? `<small>${help}</small>` : ""}</label>`;
  }

  _setupPicker(selector, value) {
    const picker = this.shadowRoot.querySelector(selector);
    picker.hass = this._hass;
    picker.value = value;
    picker.setAttribute("allow-custom-entity", "");
  }

  _setupCommandEntities() {
    const picker = this.shadowRoot.querySelector("#command-entity");
    picker.hass = this._hass;
    picker.setAttribute("allow-custom-entity", "");
    picker.addEventListener("value-changed", (event) => {
      const value = event.detail?.value;
      if (value && !this._entityDraft.includes(value)) this._entityDraft.push(value);
      picker.value = "";
      this._renderEntityChips();
    });
    this._renderEntityChips();
  }

  _renderEntityChips() {
    const t = this._translations();
    const root = this.shadowRoot.querySelector("#entity-chips");
    if (!root) return;
    root.innerHTML = this._entityDraft.map((entity) => `<span><code>${this._escape(entity)}</code><button type="button" data-entity="${this._escape(entity)}" aria-label="${t.remove}">×</button></span>`).join("");
    root.querySelectorAll("button").forEach((button) => button.addEventListener("click", () => {
      this._entityDraft = this._entityDraft.filter((entity) => entity !== button.dataset.entity);
      this._renderEntityChips();
    }));
  }

  _setupKnownNodes() {
    const input = this.shadowRoot.querySelector("#node-key");
    this.shadowRoot.querySelectorAll(".known-node").forEach((button) => {
      button.addEventListener("click", () => {
        input.value = button.dataset.knownKey;
        this.shadowRoot.querySelector('input[name="name"]').value = button.dataset.knownName;
        this.shadowRoot.querySelectorAll(".known-node").forEach((choice) => choice.classList.toggle("selected", choice === button));
      });
    });
    input.addEventListener("change", () => {
      const known = (this._data.known_nodes || []).find((node) => node.key.toLowerCase().startsWith(input.value.toLowerCase()));
      const name = this.shadowRoot.querySelector('input[name="name"]');
      if (known && !name.value.trim()) name.value = known.name;
    });
  }

  async _save(event, type, original, entry) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    const item = type === "settings" ? { language: data.get("language") }
      : type === "node" ? { name: data.get("name"), key: data.get("key") }
      : type === "command" ? { name: data.get("name"), command: data.get("command"), entities: this._entityDraft, actions: data.getAll("actions") }
      : { name: data.get("name"), entity_id: this.shadowRoot.querySelector("#alert-entity")?.value || "", condition: data.get("condition"), value: data.get("value"), recipients: data.getAll("recipients"), cooldown: data.get("cooldown") };
    if (type === "command" && !item.entities.length) return this._formError(this._translations().selectEntity);
    if (type === "command" && !item.actions.length) return this._formError(this._translations().selectAction);
    if (type === "alert" && !item.recipients.length) return this._formError(this._translations().selectRecipient);
    const id = type === "node" ? original?.key : original?.id;
    await this._mutate({ entry_id: entry.entry_id, action: `save_${type}`, item, ...(id ? { item_id: id } : {}) });
  }

  async _delete(type, id, entry) {
    const t = this._translations();
    if (!window.confirm(type === "node" ? t.confirmDeleteNode : type === "command" ? t.confirmDeleteCommand : t.confirmDeleteAlert)) return;
    await this._mutate({ entry_id: entry.entry_id, action: `delete_${type}`, item_id: id }, false);
  }

  async _mutate(message, dialog = true) {
    const t = this._translations();
    const button = dialog ? this.shadowRoot.querySelector("#save-dialog") : null;
    if (button) { button.disabled = true; button.textContent = t.saving; }
    try {
      await this._hass.callWS({ type: "meshcore_control/update", ...message });
      this._closeDialog();
      await this._load();
      this._toast(t.saved);
    } catch (error) {
      const message = this._errorMessage(error.message || String(error));
      if (dialog) this._formError(message);
      else this._toast(`${t.saveError}: ${message}`, true);
      if (button) { button.disabled = false; button.textContent = t.save; }
    }
  }

  _formError(message) {
    const error = this.shadowRoot.querySelector("#form-error");
    if (error) { error.hidden = false; error.textContent = message; }
  }

  _errorMessage(message) {
    const t = this._translations();
    return t.errors?.[message] || message;
  }

  _closeDialog() {
    const root = this.shadowRoot.querySelector("#dialog-root");
    if (root) root.innerHTML = "";
  }

  _toast(message, error = false) {
    const toast = this.shadowRoot.querySelector("#toast");
    if (!toast) return;
    toast.textContent = message;
    toast.className = error ? "show toast-error" : "show";
    window.setTimeout(() => { toast.className = ""; }, 3000);
  }

  _escape(value) {
    return String(value ?? "").replace(/[&<>"']/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#039;" }[char]));
  }

  _translations() {
    const norwegian = ["nb", "nn", "no"].includes((this._hass?.language || "en").split("-")[0]);
    return norwegian ? {
      loading: "Laster administrasjon…", loadError: "Kunne ikke laste panelet", retry: "Prøv igjen", administration: "Administrasjon", subtitle: "Tilganger, kommandoer og varsler samlet på ett sted", integrationPage: "Integrasjonsside",
      nodes: "Noder med tilgang", commands: "Kommandoer", alerts: "Varsler", nodesHelp: "MeshCore-noder som kan styre Home Assistant.", commandsHelp: "Navngitte kommandoer og entitetsgrupper.", alertsHelp: "Automatiske meldinger ved tilstands- eller verdiendringer.",
      lastActivity: "Siste aktivitet", noActivity: "Ingen aktivitet er registrert ennå.", noNodes: "Ingen noder har tilgang.", noCommands: "Ingen kommandoer er opprettet.", noAlerts: "Ingen varsler er opprettet.", noEntry: "Integrasjonen har ingen konfigurert oppføring.",
      add: "Legg til", edit: "Rediger", delete: "Slett", remove: "Fjern", close: "Lukk", cancel: "Avbryt", save: "Lagre", saving: "Lagrer…", saved: "Endringene er lagret", saveError: "Kunne ikke lagre",
      addNode: "Gi node tilgang", editNode: "Rediger node", addCommand: "Ny kommando", editCommand: "Rediger kommando", addAlert: "Nytt varsel", editAlert: "Rediger varsel", settings: "Innstillinger",
      name: "Navn", knownRemoteNodes: "Kjente fjernnoder", knownRemoteNodesHelp: "Velg en node. Bare navn og det 12 tegn lange nøkkelprefikset vises.", orManual: "eller skriv inn manuelt", publicKey: "Offentlig nøkkel eller prefiks", publicKeyHelp: "12–64 heksadesimale tegn.", command: "Kommando", commandHelp: "Skriv kommandoen uten utropstegn.", entities: "Entiteter", entitiesHelp: "Velg én entitet om gangen. Valgte entiteter vises over søkefeltet.", actions: "Tillatte handlinger", entity: "Entitet", condition: "Betingelse", value: "Grense eller tilstand", recipients: "Mottakere", cooldown: "Pause mellom gjentakelser", cooldownHelp: "Undertrykker nye varsler mens betingelsen fortsatt er sann.", seconds: "sekunder", needNode: "Gi minst én node tilgang før du oppretter et varsel.",
      replyLanguage: "Språk i radiosvar", replyLanguageHelp: "Dette påvirker korte svar og feilmeldinger som sendes over MeshCore.", on: "Slå på", off: "Slå av", toggle: "Veksle", above: "Er over", below: "Er under", state: "Er lik", entityLower: "entitet", entitiesLower: "entiteter", recipientLower: "mottaker", recipientsLower: "mottakere",
      selectEntity: "Velg minst én entitet.", selectAction: "Velg minst én handling.", selectRecipient: "Velg minst én mottaker.", confirmDeleteNode: "Fjerne tilgangen for denne noden? Den fjernes også fra alle varsler.", confirmDeleteCommand: "Slette denne kommandoen?", confirmDeleteAlert: "Slette dette varselet?",
      errors: { unsupported_language: "Velg et støttet språk.", invalid_public_key: "Nøkkelen må ha 12–64 heksadesimale tegn.", node_exists: "En node med dette nøkkelprefikset finnes allerede.", invalid_command: "Kommandoen må ha 1–48 tegn og kan ikke starte med et reservert ord.", command_exists: "Kommandoen finnes allerede.", invalid_entities: "Velg minst én gyldig entitet.", invalid_actions: "Velg minst én gyldig handling.", invalid_entity: "Velg en gyldig entitet.", invalid_condition: "Velg en gyldig betingelse.", missing_alert_value: "Skriv inn en grense eller tilstand.", invalid_alert_value: "Over og under krever en numerisk verdi.", invalid_recipients: "Velg minst én node med tilgang.", invalid_cooldown: "Pausen må være et heltall.", cooldown_range: "Pausen må være mellom 0 og 86400 sekunder.", invalid_name: "Navnet må ha 1–80 tegn.", stale_item: "Elementet finnes ikke lenger. Last panelet på nytt." }
    } : {
      loading: "Loading administration…", loadError: "Could not load the panel", retry: "Try again", administration: "Administration", subtitle: "Access, commands, and alerts in one place", integrationPage: "Integration page",
      nodes: "Authorized nodes", commands: "Commands", alerts: "Alerts", nodesHelp: "MeshCore nodes allowed to control Home Assistant.", commandsHelp: "Named commands and entity groups.", alertsHelp: "Automatic messages for state or value changes.",
      lastActivity: "Last activity", noActivity: "No activity has been recorded yet.", noNodes: "No nodes are authorized.", noCommands: "No commands have been created.", noAlerts: "No alerts have been created.", noEntry: "The integration has no configured entry.",
      add: "Add", edit: "Edit", delete: "Delete", remove: "Remove", close: "Close", cancel: "Cancel", save: "Save", saving: "Saving…", saved: "Changes saved", saveError: "Could not save",
      addNode: "Authorize node", editNode: "Edit node", addCommand: "New command", editCommand: "Edit command", addAlert: "New alert", editAlert: "Edit alert", settings: "Settings",
      name: "Name", knownRemoteNodes: "Known remote nodes", knownRemoteNodesHelp: "Select a node. Only its name and 12-character key prefix are shown.", orManual: "or enter manually", publicKey: "Public key or prefix", publicKeyHelp: "12–64 hexadecimal characters.", command: "Command", commandHelp: "Enter the command without an exclamation mark.", entities: "Entities", entitiesHelp: "Select one entity at a time. Selected entities appear above the search field.", actions: "Allowed actions", entity: "Entity", condition: "Condition", value: "Threshold or state", recipients: "Recipients", cooldown: "Repeat cooldown", cooldownHelp: "Suppresses new alerts while the condition remains true.", seconds: "seconds", needNode: "Authorize at least one node before creating an alert.",
      replyLanguage: "Radio reply language", replyLanguageHelp: "This controls short replies and errors sent over MeshCore.", on: "Turn on", off: "Turn off", toggle: "Toggle", above: "Is above", below: "Is below", state: "Equals", entityLower: "entity", entitiesLower: "entities", recipientLower: "recipient", recipientsLower: "recipients",
      selectEntity: "Select at least one entity.", selectAction: "Select at least one action.", selectRecipient: "Select at least one recipient.", confirmDeleteNode: "Remove access for this node? It will also be removed from all alerts.", confirmDeleteCommand: "Delete this command?", confirmDeleteAlert: "Delete this alert?",
      errors: { unsupported_language: "Select a supported language.", invalid_public_key: "The key must contain 12–64 hexadecimal characters.", node_exists: "A node with this key prefix already exists.", invalid_command: "The command must contain 1–48 characters and not start with a reserved word.", command_exists: "That command already exists.", invalid_entities: "Select at least one valid entity.", invalid_actions: "Select at least one valid action.", invalid_entity: "Select a valid entity.", invalid_condition: "Select a valid condition.", missing_alert_value: "Enter a threshold or state.", invalid_alert_value: "Above and below require a numeric value.", invalid_recipients: "Select at least one authorized node.", invalid_cooldown: "Cooldown must be a whole number.", cooldown_range: "Cooldown must be between 0 and 86400 seconds.", invalid_name: "The name must contain 1–80 characters.", stale_item: "The item no longer exists. Reload the panel." }
    };
  }

  _styles() {
    return `
      :host { display:block; min-height:100%; background:var(--primary-background-color); color:var(--primary-text-color); font-family:var(--paper-font-body1_-_font-family, sans-serif); }
      * { box-sizing:border-box; } main { max-width:1180px; margin:0 auto; padding:32px 22px 64px; }
      .hero { display:flex; align-items:center; justify-content:space-between; gap:24px; margin-bottom:24px; }
      .eyebrow { color:var(--primary-color); font-size:12px; font-weight:700; letter-spacing:.1em; text-transform:uppercase; margin-bottom:5px; }
      h1 { font-size:32px; line-height:1.15; margin:0 0 6px; } h2 { font-size:20px; margin:0 0 5px; } p { color:var(--secondary-text-color); margin:0; line-height:1.45; }
      button { border:0; border-radius:9px; padding:10px 15px; font:inherit; font-weight:600; cursor:pointer; display:inline-flex; align-items:center; justify-content:center; gap:7px; }
      button:disabled { opacity:.6; cursor:wait; } button.primary { background:var(--primary-color); color:var(--text-primary-color, white); } button.secondary { color:var(--primary-text-color); background:var(--secondary-background-color); border:1px solid var(--divider-color); }
      button.compact { padding:8px 12px; white-space:nowrap; } button.icon { width:38px; height:38px; padding:0; color:var(--secondary-text-color); background:transparent; } button.icon:hover { background:var(--secondary-background-color); color:var(--primary-text-color); } button.danger:hover { color:var(--error-color); }
      .summary { display:grid; grid-template-columns:repeat(3, minmax(125px, 1fr)) minmax(230px, 1.5fr); gap:12px; margin-bottom:16px; }
      .stat,.summary-setting { min-height:88px; padding:16px; border-radius:14px; background:var(--card-background-color); box-shadow:var(--ha-card-box-shadow); }
      .stat { display:grid; grid-template-columns:auto 1fr; grid-template-rows:1fr 1fr; column-gap:13px; align-items:center; } .stat ha-icon { grid-row:1/3; color:var(--primary-color); --mdc-icon-size:28px; } .stat strong { font-size:24px; align-self:end; } .stat span { color:var(--secondary-text-color); font-size:13px; align-self:start; }
      .summary-setting { width:100%; border:0; display:flex; justify-content:flex-start; color:var(--primary-text-color); text-align:left; } .summary-setting > ha-icon:first-child { color:var(--primary-color); margin-right:4px; } .summary-setting span { display:flex; flex-direction:column; flex:1; } .summary-setting small { color:var(--secondary-text-color); font-weight:400; }
      section { background:var(--card-background-color); border-radius:14px; box-shadow:var(--ha-card-box-shadow); }
      section.activity { display:flex; align-items:center; gap:15px; padding:16px 20px; margin-bottom:16px; border-left:4px solid var(--primary-color); } .activity > ha-icon { color:var(--primary-color); } .activity div { display:flex; flex-wrap:wrap; gap:4px 10px; align-items:baseline; } .activity small { width:100%; color:var(--secondary-text-color); } .activity span { color:var(--secondary-text-color); }
      .grid { display:grid; grid-template-columns:1fr 1fr; gap:16px; align-items:start; } .card { overflow:hidden; } .nodes-card { grid-column:1/-1; }
      .card-head { min-height:85px; display:flex; justify-content:space-between; align-items:flex-start; gap:18px; padding:20px; border-bottom:1px solid var(--divider-color); } .card-head p { font-size:13px; }
      .items { padding:0 20px; } .item { display:flex; align-items:center; justify-content:space-between; gap:14px; min-height:77px; padding:14px 0; border-bottom:1px solid var(--divider-color); } .item:last-child { border-bottom:0; } .item-main { min-width:0; } .item-main > strong { display:block; margin-bottom:5px; overflow-wrap:anywhere; } .item-main > div { color:var(--secondary-text-color); font-size:13px; line-height:1.65; overflow-wrap:anywhere; } .item-actions { display:flex; flex-shrink:0; }
      code { font-family:var(--code-font-family, monospace); } .tags span { display:inline-block; padding:1px 7px; margin:3px 4px 0 0; border-radius:12px; background:var(--secondary-background-color); }
      .empty { min-height:92px; display:flex; align-items:center; justify-content:center; flex-direction:column; gap:8px; color:var(--secondary-text-color); font-size:13px; } .empty ha-icon { opacity:.65; }
      .backdrop { position:fixed; inset:0; z-index:10; display:flex; align-items:center; justify-content:center; padding:20px; background:rgba(0,0,0,.55); } .dialog { width:min(570px, 100%); max-height:calc(100vh - 40px); overflow:auto; border-radius:16px; background:var(--card-background-color); box-shadow:0 12px 40px rgba(0,0,0,.35); } .dialog-head { position:sticky; top:0; z-index:1; display:flex; align-items:center; justify-content:space-between; padding:18px 22px; background:var(--card-background-color); border-bottom:1px solid var(--divider-color); } .dialog-head h2 { margin:0; }
      form { padding:20px 22px 22px; } .field { display:flex; flex-direction:column; gap:7px; margin-bottom:18px; font-weight:600; } .field > small { color:var(--secondary-text-color); font-weight:400; line-height:1.4; }
      input,select { width:100%; min-height:45px; padding:10px 12px; color:var(--primary-text-color); background:var(--card-background-color); border:1px solid var(--divider-color); border-radius:8px; font:inherit; outline:none; } input:focus,select:focus { border-color:var(--primary-color); box-shadow:0 0 0 1px var(--primary-color); }
      .prefixed,.suffixed { display:flex; align-items:center; border:1px solid var(--divider-color); border-radius:8px; overflow:hidden; } .prefixed:focus-within,.suffixed:focus-within { border-color:var(--primary-color); box-shadow:0 0 0 1px var(--primary-color); } .prefixed span,.suffixed span { padding:0 12px; color:var(--secondary-text-color); } .prefixed input,.suffixed input { border:0; border-radius:0; box-shadow:none; }
      .two-cols { display:grid; grid-template-columns:1fr 1fr; gap:14px; } .checks { display:flex; flex-wrap:wrap; gap:9px; } .checks.vertical { flex-direction:column; } .checks label { display:flex; align-items:center; gap:8px; padding:9px 11px; background:var(--secondary-background-color); border-radius:8px; font-weight:400; cursor:pointer; } .checks input { width:18px; min-height:18px; margin:0; accent-color:var(--primary-color); }
      .known-nodes { display:grid; grid-template-columns:1fr 1fr; gap:8px; } button.known-node { min-width:0; padding:11px 12px; flex-direction:column; align-items:flex-start; gap:3px; color:var(--primary-text-color); background:var(--secondary-background-color); border:1px solid transparent; text-align:left; } button.known-node code { color:var(--secondary-text-color); font-size:12px; } button.known-node.selected { border-color:var(--primary-color); background:color-mix(in srgb, var(--primary-color) 10%, var(--card-background-color)); } .or { display:flex; align-items:center; gap:10px; margin:-3px 0 15px; color:var(--secondary-text-color); font-size:12px; } .or:before,.or:after { content:""; height:1px; flex:1; background:var(--divider-color); }
      .entity-chips { display:flex; flex-wrap:wrap; gap:7px; } .entity-chips > span { display:flex; align-items:center; gap:4px; padding:5px 6px 5px 9px; border-radius:8px; background:var(--secondary-background-color); } .entity-chips button { width:24px; height:24px; padding:0; background:transparent; color:var(--secondary-text-color); }
      .warning,.form-error { padding:10px 12px; border-radius:8px; color:var(--error-color); background:color-mix(in srgb, var(--error-color) 10%, transparent); font-weight:400; } .form-error { margin:4px 0 16px; }
      .dialog-actions { display:flex; justify-content:flex-end; gap:10px; padding-top:5px; }
      #toast { position:fixed; z-index:20; left:50%; bottom:25px; transform:translate(-50%, 20px); padding:11px 18px; border-radius:9px; color:white; background:#2e7d32; opacity:0; pointer-events:none; transition:.2s; box-shadow:0 4px 18px rgba(0,0,0,.3); } #toast.show { opacity:1; transform:translate(-50%, 0); } #toast.toast-error { background:var(--error-color); }
      .loading,.error-page,.empty-page { padding:60px 24px; text-align:center; } .error-page p { margin:8px 0 20px; }
      @media (max-width:800px) { .summary { grid-template-columns:repeat(3, 1fr); } .summary-setting { grid-column:1/-1; } .grid { grid-template-columns:1fr; } .nodes-card { grid-column:auto; } }
      @media (max-width:600px) { main { padding:20px 12px 40px; } .hero { align-items:flex-start; } .hero .secondary { padding:9px; font-size:0; } .hero .secondary:after { content:"⋮"; font-size:20px; } h1 { font-size:27px; } .summary { gap:8px; } .stat { display:flex; min-width:0; flex-direction:column; justify-content:center; gap:3px; padding:10px 5px; text-align:center; } .stat ha-icon { display:none; } .stat strong { font-size:21px; } .stat span { font-size:11px; } .card-head { padding:17px; } .items { padding:0 17px; } .two-cols,.known-nodes { grid-template-columns:1fr; gap:8px; } .two-cols { gap:0; } .backdrop { align-items:flex-end; padding:0; } .dialog { width:100%; max-height:92vh; border-radius:16px 16px 0 0; } }
    `;
  }
}

if (!customElements.get("meshcore-control-panel")) {
  customElements.define("meshcore-control-panel", MeshCoreControlPanel);
}
