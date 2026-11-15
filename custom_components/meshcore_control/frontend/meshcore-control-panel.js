class MeshCoreControlPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._loaded = false;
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
      this.shadowRoot.innerHTML = `<style>${this._styles()}</style><div class="error">${t.loadError}: ${this._escape(error.message || error)}</div>`;
    }
  }

  _render() {
    const t = this._translations();
    const entries = this._data.entries || [];
    const content = entries.map((entry) => {
      const nodes = entry.nodes.map((node) => `<tr><td>${this._escape(node.name)}</td><td><code>${this._escape(node.key.slice(0, 12))}</code></td></tr>`).join("");
      const commands = entry.commands.map((command) => `<tr><td><code>!${this._escape(command.command)}</code></td><td>${this._escape(command.entities.join(", "))}</td><td>${this._escape(command.actions.join(", "))}</td></tr>`).join("");
      const alerts = entry.alerts.map((alert) => `<tr><td>${this._escape(alert.name)}</td><td>${this._escape(alert.entity_id)}</td><td>${this._escape(alert.condition)} ${this._escape(alert.value)}</td></tr>`).join("");
      const activity = entry.last_activity
        ? `${this._escape(entry.last_activity.node)} · ${this._escape(entry.last_activity.command)} · ${this._escape(entry.last_activity.result)}<br><small>${this._escape(new Date(entry.last_activity.time).toLocaleString())}</small>`
        : t.noActivity;
      return `<main>
        <header><div><h1>MeshCore Control</h1><p>${t.subtitle}</p></div><button id="configure">${t.configure}</button></header>
        <section class="activity"><strong>${t.lastActivity}</strong><div>${activity}</div></section>
        ${this._card(t.nodes, nodes, [t.name, t.publicKey], t.noNodes)}
        ${this._card(t.commands, commands, [t.command, t.entities, t.actions], t.noCommands)}
        ${this._card(t.alerts, alerts, [t.name, t.entity, t.condition], t.noAlerts)}
      </main>`;
    }).join("") || `<main><h1>MeshCore Control</h1><p>${t.noEntry}</p></main>`;
    this.shadowRoot.innerHTML = `<style>${this._styles()}</style>${content}`;
    this.shadowRoot.querySelectorAll("#configure").forEach((button) => button.addEventListener("click", () => {
      history.pushState(null, "", "/config/integrations/integration/meshcore_control");
      window.dispatchEvent(new Event("location-changed"));
    }));
  }

  _card(title, rows, headings, empty) {
    const head = headings.map((heading) => `<th>${heading}</th>`).join("");
    return `<section><h2>${title}</h2>${rows ? `<div class="table"><table><thead><tr>${head}</tr></thead><tbody>${rows}</tbody></table></div>` : `<p class="empty">${empty}</p>`}</section>`;
  }

  _escape(value) {
    return String(value ?? "").replace(/[&<>"']/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#039;" }[char]));
  }

  _translations() {
    const norwegian = ["nb", "nn", "no"].includes((this._hass?.language || "en").split("-")[0]);
    return norwegian ? {
      loading: "Laster MeshCore Control…", loadError: "Kunne ikke laste", subtitle: "Home Assistant-kommandoer og varsler uten internett",
      configure: "Konfigurer", lastActivity: "Siste aktivitet", noActivity: "Ingen aktivitet ennå",
      nodes: "Noder med tilgang", name: "Navn", publicKey: "Offentlig nøkkel-prefiks", noNodes: "Ingen noder har tilgang.",
      commands: "Kommandoer og grupper", command: "Kommando", entities: "Entiteter", actions: "Handlinger", noCommands: "Ingen kommandoer er konfigurert.",
      alerts: "Varsler", entity: "Entitet", condition: "Betingelse", noAlerts: "Ingen varsler er konfigurert.", noEntry: "Integrasjonen har ingen konfigurert oppføring."
    } : {
      loading: "Loading MeshCore Control…", loadError: "Could not load", subtitle: "Off-grid Home Assistant commands and alerts",
      configure: "Configure", lastActivity: "Last activity", noActivity: "No activity yet",
      nodes: "Authorized nodes", name: "Name", publicKey: "Public key prefix", noNodes: "No nodes are authorized.",
      commands: "Commands and groups", command: "Command", entities: "Entities", actions: "Actions", noCommands: "No commands are configured.",
      alerts: "Alerts", entity: "Entity", condition: "Condition", noAlerts: "No alerts are configured.", noEntry: "The integration has no configured entry."
    };
  }

  _styles() {
    return `
      :host { display:block; min-height:100%; background:var(--primary-background-color); color:var(--primary-text-color); font-family:var(--paper-font-body1_-_font-family, sans-serif); }
      main { max-width:1100px; margin:0 auto; padding:32px 20px 64px; }
      header { display:flex; align-items:center; justify-content:space-between; gap:20px; margin-bottom:24px; }
      h1 { font-size:30px; margin:0 0 5px; } h2 { font-size:20px; margin:0 0 18px; } p { color:var(--secondary-text-color); margin:0; }
      section { background:var(--card-background-color); border-radius:14px; box-shadow:var(--ha-card-box-shadow); padding:22px; margin:16px 0; }
      section.activity { display:flex; align-items:center; justify-content:space-between; border-left:5px solid var(--primary-color); }
      button { background:var(--primary-color); color:var(--text-primary-color, white); border:0; border-radius:8px; padding:11px 18px; font:inherit; font-weight:600; cursor:pointer; }
      .table { overflow-x:auto; } table { width:100%; border-collapse:collapse; } th { color:var(--secondary-text-color); font-size:12px; text-transform:uppercase; letter-spacing:.04em; text-align:left; }
      th, td { padding:11px 8px; border-bottom:1px solid var(--divider-color); vertical-align:top; } tbody tr:last-child td { border-bottom:0; }
      code { font-family:var(--code-font-family, monospace); } small,.empty { color:var(--secondary-text-color); }
      .loading,.error { padding:40px; } .error { color:var(--error-color); }
      @media (max-width:600px) { main { padding:20px 12px 40px; } header { align-items:flex-start; } section.activity { align-items:flex-start; flex-direction:column; } }
    `;
  }
}

if (!customElements.get("meshcore-control-panel")) {
  customElements.define("meshcore-control-panel", MeshCoreControlPanel);
}
