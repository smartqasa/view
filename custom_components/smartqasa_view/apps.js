// View apps, loaded locally by the HA custom panel. All server values use text nodes.
const styles = `
  :host {
    display:block; height:100%; color:var(--primary-text-color);
    background:var(--primary-background-color); font: 14px/1.5 var(--paper-font-body1_-_font-family, Roboto, sans-serif);
    --line:var(--divider-color); --card:var(--card-background-color);
    --accent:var(--primary-color); --muted:var(--secondary-text-color);
    --tint:color-mix(in srgb, var(--accent) 10%, var(--card));
  }
  * { box-sizing:border-box }
  [hidden] { display:none !important }
  .page { height:100%; overflow:auto }
  header { position:sticky; top:0; z-index:1; display:flex; align-items:center; gap:12px; min-height:56px;
    padding:0 16px 0 4px; background:var(--app-header-background-color, var(--card));
    color:var(--app-header-text-color); box-shadow:0 1px var(--line) }
  header strong { font-size:20px; font-weight:500; flex:1 }
  main { max-width:996px; margin:auto; padding:28px 28px 64px }
  h1, h2, h3, p { margin:0; overflow-wrap:anywhere }
  h1 { font-size:26px; font-weight:500; line-height:1.3; margin-bottom:6px }
  h2 { font-size:18px; font-weight:500; line-height:1.5 }
  h3, strong { font-size:15px; font-weight:500 }
  p, small, .subtle { color:var(--muted) }
  small { font-size:13px }
  button, input, select { border-radius:10px; font:inherit; color:inherit; min-height:42px }
  button { cursor:pointer; font-weight:500; padding:0 16px; background:transparent; color:var(--accent);
    border:1px solid var(--line); transition:background .16s; white-space:nowrap }
  button:hover:enabled { background:var(--tint) }
  button.main { border-color:transparent; color:var(--text-primary-color,white); background:var(--accent) }
  button.main:hover:enabled { background:color-mix(in srgb, var(--accent) 90%, black) }
  button.flat { border-color:transparent; padding:0 10px }
  button.warn, .error { color:var(--error-color) }
  button:disabled { cursor:default; opacity:.48 }
  :focus-visible { outline:2px solid var(--accent); outline-offset:2px }
  label { display:grid; gap:5px; font-size:13px; font-weight:500; min-width:0 }
  input,select { font-size:15px; font-weight:400; min-width:0; width:100%; padding:0 11px; border:1px solid var(--line);
    background:var(--card) }
  section, article { border-radius:16px; border:1px solid var(--line); overflow:hidden; background:var(--card) }
  section, .block { margin-top:22px }
  .padded { padding:21px 23px }
  .row { display:flex; flex-wrap:wrap; gap:12px; align-items:center }
  .row .grow { flex:1; min-width:170px; overflow-wrap:anywhere }
  form { display:grid; grid-template-columns:minmax(0,1fr) auto; align-items:end; gap:12px; margin:16px 0 8px }
  .symbol { display:grid; place-items:center; width:44px; height:44px; color:var(--accent); background:var(--tint);
    border-radius:13px; flex:none }
  .chip { display:flex; align-items:center; gap:7px; font-weight:500; font-size:13px; color:var(--muted) }
  .chip::before { content:""; width:8px; height:8px; border-radius:50%; background:currentColor }
  .good { color:var(--success-color,#2e8555) }
  .note { background:var(--tint); border-radius:10px; padding:12px 16px; margin-top:14px }
  progress { width:100%; height:6px; accent-color:var(--accent); margin-top:14px }
  .delete { color:white; background:#b3261e; border-color:transparent }
  button.delete:enabled:hover { background:#8c2019 }
  .danger { color:var(--error-color); margin:12px 0 14px }
  .divider { border-top:1px solid var(--line); margin-top:18px; padding-top:18px }
  .selection { display:grid; grid-template-columns:minmax(0,1fr) auto; gap:16px; align-items:center; margin-top:16px }
  #state { margin-top:18px }
  #choice { margin-top:16px }
  #empty { margin-top:12px }
  #minutes { display:block; margin-top:6px }
  #remove { margin-top:14px }
  #remove p { overflow-wrap:anywhere }
  h1 { margin-top:0 }
  @media(max-width:740px) {
    main { padding:20px 14px 60px }
    h1 { font-size:23px }
    .padded { padding:16px }
    form, .selection { grid-template-columns:1fr }
    .selection { gap:7px }
    .chip { font-size:12px }
    input,select { font-size:16px }
    #show, .delete { width:100% }
  }
`;

const stages = {
  offered: "Waiting for tablet", claimed: "Preparing", downloading: "Downloading",
  verifying: "Verifying APK", linking: "Verifying APK", installing: "Waiting for Android",
  removing: "Waiting for Android", installed: "Installation confirmed", uninstalled: "Uninstalled from tablet",
  unconfirmed: "Result unconfirmed", failed: "Request failed",
};
const reasons = {
  network: "The tablet couldn’t download the file. Check the link and connection.",
  blocked: "The tablet blocked this operation. Check its safety requirements.",
  invalid: "The tablet couldn’t verify the app information.",
  too_large: "The file or app list exceeds the supported size.",
  mismatch: "The package changed. Check the file or request a fresh app list.",
  downgrade: "A newer version is already installed.",
  denied: "Check Remote app management and the secure connection on this tablet.",
  installer: "Android couldn’t complete the operation. Check the tablet’s installation policy.",
  timeout: "The request expired. Check the tablet’s connection and try again.",
  cancelled: "The request was cancelled.",
  in_use: "The app is in use. Close it on the tablet before trying again.",
};
const running = new Set(["offered","claimed","linking","downloading","verifying","installing","removing"]);
const element = (tag, text, cls) => {
  const node = document.createElement(tag);
  if (text != null) node.textContent = text;
  if (cls) node.className = cls;
  return node;
};
const button = (label, act, cls) => {
  const node = element("button", label, cls);
  node.type = "button";
  node.onclick = act;
  return node;
};
const symbol = name => {
  const box = element("div", null, "symbol");
  const icon = element("ha-icon");
  icon.setAttribute("icon", "mdi:" + name);
  box.append(icon);
  return box;
};
const version = meta => "Version " + meta.version_name + " · Build " + meta.version_code;

class ViewApps extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({mode:"open"});
    // Only static content is parsed as HTML. Device-supplied values are text nodes.
    this.shadowRoot.innerHTML = `<style>${styles}</style>
      <div class="page">
        <header><ha-menu-button></ha-menu-button><strong>View apps</strong></header>
        <main>
          <h1>Manage tablet apps</h1>
          <div id="error" class="note" role="alert" hidden></div>
          <div id="content" hidden>
            <div class="selection">
              <label>provisioned View Kiosk tablet<select id="device"></select></label>
              <span id="ready" class="chip"></span>
            </div>
            <p class="note" id="setup" hidden>On the provisioned View Kiosk tablet, enable Remote app management and return to the dashboard.</p>
            <section class="padded">
              <div class="row">
                <div class="symbol"><ha-icon icon="mdi:download-outline"></ha-icon></div>
                <div class="grow"><h2>Install or update</h2><p>View checks the signed APK and installs it without opening the app.</p></div>
              </div>
              <form>
                <label>APK web link<input id="url" type="url" placeholder="https://example.com/app.apk"
                  maxlength="2048" required autocomplete="off" spellcheck="false" autocapitalize="none"></label>
                <button class="main" id="install">Install</button>
              </form>
              <small>Use a direct public HTTPS link to a single APK up to 200 MiB.</small>
            </section>
            <article class="padded" id="state" aria-live="polite" hidden></article>
            <section class="padded">
              <div class="row">
                <div class="symbol"><ha-icon icon="mdi:apps"></ha-icon></div>
                <div class="grow"><h2>Installed apps</h2>
                  <p>Request a temporary list of apps eligible for removal on this tablet.</p></div>
                <button id="show">Show eligible apps</button>
              </div>
              <div class="divider" id="inventory" hidden>
                <p id="empty" hidden>No eligible apps were found on this tablet.</p>
                <label id="choice">App to uninstall<select id="apps"></select></label>
                <small id="minutes"></small>
                <div id="remove" hidden>
                  <h3 id="name"></h3><p id="package"></p>
                  <p class="danger" id="warning"></p>
                  <button id="uninstall" class="delete" aria-describedby="warning">Uninstall from tablet</button>
                </div>
              </div>
            </section>
          </div>
        </main>
      </div>`;
    this.$ = id => this.shadowRoot.getElementById(id);
    if (location.protocol === "http:") {
      this.$("setup").textContent = "On the enrolled tablet, allow Local HTTP access on this home network, then enable Remote app management and return to the dashboard.";
    }
    this.sequence = 0;
    this.$("device").onchange = () => {
      this.hideList();
      this.$("url").value = "";
      this.showError("");
      this.render(this.devices);
      this.request("status");
    };
    this.shadowRoot.querySelector("form").onsubmit = event => {
      event.preventDefault();
      const target = this.$("device").value;
      const url = this.$("url").value.trim();
      if (!/^https:\/\/[a-z0-9.-]+(?::443)?\/[a-z0-9._~+/@-]+\.apk$/i.test(url)) {
        this.showError("Use a public HTTPS .apk link without account details, a query or a fragment.");
        return;
      }
      if (target && !this.$("install").disabled) this.request("install", {target, url});
    };
    this.$("show").onclick = () => this.request("list", {target:this.$("device").value});
    this.$("apps").onchange = () => this.describe();
    this.$("uninstall").onclick = () => {
      const target = this.$("device").value;
      const item_id = this.$("apps").value;
      if (target && item_id && this.listId && this.listTarget === target) {
        this.request("uninstall",{target,list_id:this.listId,item_id});
      }
    };
    this.visible = () => {
      clearTimeout(this.timer);
      if (document.hidden) this.hideList();
      else this.request("status");
    };
  }

  set hass(value) {
    const changed = this._hass?.connection !== value.connection || this._hass?.user?.id !== value.user?.id;
    this._hass = value;
    this.shadowRoot.querySelector("ha-menu-button").hass = value;
    if (changed && this.isConnected) this.begin();
  }
  set narrow(value) { this.shadowRoot.querySelector("ha-menu-button").narrow = value; }
  connectedCallback() {
    document.addEventListener("visibilitychange",this.visible);
    if (this._hass) this.begin();
  }
  disconnectedCallback() {
    document.removeEventListener("visibilitychange",this.visible);
    clearTimeout(this.timer);
    this.sequence++;
    this.hideList();
  }
  begin() {
    this.sequence++;
    this.busy = false;
    this.hideList(false);
    this.$("device").replaceChildren();
    delete this.$("device").dataset.list;
    this.$("url").value = "";
    this.$("content").hidden = true;
    this.request("status");
  }
  showError(message) {
    this.$("error").textContent = message;
    this.$("error").hidden = !message;
  }
  call(payload) { return this._hass.callApi("POST","smartqasa_view/v1/apps",payload); }

  hideList(cancel = true) {
    if (cancel && this.listId) {
      // A missing response still expires server-side. No retries.
      this.call({action:"cancel",target:this.listTarget,request_id:this.listId}).catch(() => {});
    }
    this.listId = this.listTarget = undefined;
    this.items = [];
    this.$("inventory").hidden = true;
    this.$("apps").replaceChildren();
    for (const id of ["name","package","warning"]) this.$(id).textContent = "";
    this.$("remove").hidden = true;
    clearTimeout(this.expiry);
    clearInterval(this.countdown);
  }

  async request(action, data = {}) {
    if (!this.isConnected || !this._hass || this.busy === "edit") return;
    clearTimeout(this.timer);
    const edit = action !== "status";
    if (edit) {
      this.showError("");
      this.hideList(false);
      this.$("device").disabled = true;
      this.$("install").disabled = this.$("show").disabled = true;
    } else if (this.listId && this.$("inventory").hidden) data.list_id = this.listId;
    const generation = ++this.sequence;
    this.busy = edit ? "edit" : "read";
    try {
      const state = await this.call({action, ...data});
      if (generation !== this.sequence) return;
      if (this.$("content").hidden) this.showError("");
      this.$("content").hidden = false;
      if (action === "list") {
        const job = state.devices.find(d => d.target === data.target)?.job;
        if (job?.operation === "list") {
          this.listId = job.request_id;
          this.listTarget = data.target;
          if (document.hidden) this.hideList();
        }
      }
      this.render(state.devices);
    } catch (err) {
      if (generation !== this.sequence) return;
      this.hideList();
      this.showError(err?.body?.message || err?.message || "Couldn’t reach View. Check the result before trying again.");
      if (edit && this.devices) this.render(this.devices);
      else this.$("content").hidden = true;
    } finally {
      if (generation === this.sequence) {
        this.busy = false;
        if (this.isConnected && !document.hidden) {
          this.timer = setTimeout(() => this.request("status"), this.active ? 900 : 4000);
        }
      }
    }
  }

  render(devices) {
    // Keep inventory only in this on-demand selection. Discard it on navigation or timeout.
    const select = this.$("device");
    const previous = select.value;
    const current = devices.find(d => d.target === previous);
    const job = current?.job;
    const options = devices.map(d => [d.label,d.target]);
    if (select.dataset.list !== JSON.stringify(options)) {
      select.replaceChildren(new Option(devices.length ? "Choose a tablet" : "No tablet connected",""),
        ...options.map(([name,id]) => new Option(name,id)));
      select.dataset.list = JSON.stringify(options);
      select.value = current ? previous : "";
    }
    select.disabled = !devices.length;
    this.$("setup").hidden = !!devices.length;
    this.$("ready").textContent = devices.length + (devices.length === 1 ? " tablet connected" : " tablets connected");
    this.$("ready").classList.toggle("good",!!devices.length);
    if (previous && !current) {
      this.showError("This connection ended. Check the tablet before retrying an operation.");
      this.$("url").value = "";
    }
    this.active = !!(current?.busy || running.has(job?.stage));
    this.$("install").disabled = this.active || !current?.install;
    this.$("show").disabled = this.active || !current?.removal;
    this.$("show").textContent = job?.stage === "listed" && this.listId ? "Refresh list" : "Show eligible apps";
    if (job?.stage === "listed" && job.request_id === this.listId && job.apps && !document.hidden) {
      this.displayList(current, job);
    } else if (!current || job?.request_id !== this.listId || job?.stage === "failed") {
      this.hideList(false);
    }
    for (const d of devices) if (d.job) delete d.job.apps;
    this.devices = devices;
    this.status(current);
  }

  displayList(current, job) {
    if (this.$("inventory").hidden) {
      this.items = job.apps;
      this.$("apps").replaceChildren(new Option("Choose an app",""), ...this.items.map(
        item => new Option(item.label + " · " + item.version_name + " · " + item.package_name, item.item_id)));
      this.$("inventory").hidden = false;
      this.$("choice").hidden = !this.items.length;
      this.$("empty").hidden = !!this.items.length;
      const until = performance.now() + job.seconds_left * 1000;
      const tick = () => {
        const left = Math.max(0, Math.ceil((until - performance.now()) / 1000));
        this.$("minutes").textContent = "Private list for " + current.label + " · Expires in " + left + " seconds";
      };
      tick();
      this.countdown = setInterval(tick, 1000);
      this.expiry = setTimeout(() => this.hideList(), job.seconds_left * 1000);
    }
  }

  describe() {
    const item = this.items.find(i => i.item_id === this.$("apps").value);
    this.$("remove").hidden = !item;
    if (!item) return;
    const label = this.$("device").selectedOptions[0].text;
    this.$("name").textContent = item.label + " · Version " + item.version_name + " (build " + item.version_code + ")";
    this.$("package").textContent = item.package_name;
    this.$("warning").textContent = "Uninstalling " + item.label + " from " + label + " permanently deletes its local app data.";
  }

  status(current) {
    const area = this.$("state");
    const job = current?.job;
    area.hidden = !current?.busy && (!job || job.stage === "listed");
    if (area.hidden) { area.replaceChildren(); return; }
    if (current.busy) { area.textContent = "Another administrator is working on this tablet."; return; }
    const row = element("div", null, "row");
    const copy = element("div", null, "grow");
    let title = stages[job.stage];
    if (job.stage === "downloading" && job.progress != null) title += " · " + job.progress + "%";
    if (job.operation === "list" && job.stage === "claimed") title = "Getting eligible apps";
    if (job.error === "cancelled") title = "Request cancelled";
    const success = ["installed","uninstalled"].includes(job.stage);
    copy.append(element("h3", title, success ? "good" : job.error ? "error" : ""));
    let detail = current.label;
    if (job.stage === "installed") detail += " · " + job.package_name + " · Version " + job.version_name;
    copy.append(element("p",detail));
    row.append(symbol(success ? "check-circle-outline" : job.error ? "alert-circle-outline" : "tablet"),copy);
    if (running.has(job.stage) && !["installing","removing"].includes(job.stage)) {
      row.append(button("Cancel", () => this.request("cancel",{target:current.target,request_id:job.request_id}),"flat"));
    }
    area.replaceChildren(row);
    if (running.has(job.stage)) {
      const meter = element("progress");
      meter.max = 100;
      meter.setAttribute("aria-label", title);
      if (job.stage === "downloading" && job.progress != null) meter.value = job.progress;
      area.append(meter);
    } else if (job.stage === "unconfirmed") {
      area.append(element("p","Android may have finished. Check this tablet before trying again.", "note"));
    } else if (job.error && job.error !== "cancelled") {
      area.append(element("p",reasons[job.error],"note"));
    }
  }
}
if (!customElements.get("smartqasa-view-apps")) customElements.define("smartqasa-view-apps", ViewApps);
