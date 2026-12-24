/* The Vigimail page. One web component, without any library or build step.
 *
 * What comes from emails is only ever written as text, never as HTML.
 */

const TOPICS = {
  delivery: "mdi:package-variant-closed",
  appointment: "mdi:calendar-account-outline",
  trip: "mdi:airplane",
  money: "mdi:credit-card-outline",
  message: "mdi:email-outline",
};
const KINDS = {
  dates: "mdi:calendar-clock",
  event: "mdi:bullhorn-outline",
  change: "mdi:trending-up",
  absence: "mdi:email-off-outline",
  total: "mdi:sigma",
};

const STYLE = `
  :host { display: block; min-height: 100%; background: var(--primary-background-color);
    color: var(--primary-text-color); font-family: var(--ha-font-family-body, Roboto, sans-serif);
    font-size: 15px; line-height: 1.5; }
  * { box-sizing: border-box; }
  [hidden] { display: none !important; }
  .bar { position: sticky; top: 0; z-index: 2; display: flex; align-items: center; gap: 8px;
    height: var(--header-height, 56px); padding: 0 16px;
    background: var(--app-header-background-color, var(--primary-background-color));
    color: var(--app-header-text-color, var(--primary-text-color));
    border-bottom: 1px solid var(--divider-color); }
  .bar h1 { flex: 1; margin: 0; font-size: 20px; font-weight: 400; }
  .bar button { color: inherit; }
  main { max-width: 1120px; margin: 0 auto; padding: 24px 16px 48px; }
  .columns { display: grid; grid-template-columns: minmax(0, 3fr) minmax(0, 2fr); gap: 16px;
    align-items: start; }
  .column { display: grid; gap: 16px; }
  section { background: var(--ha-card-background, var(--card-background-color));
    border: 1px solid var(--ha-card-border-color, var(--divider-color));
    border-radius: var(--ha-card-border-radius, 12px); padding: 18px 20px; }
  section:empty { display: none; }
  .ask { margin-bottom: 16px; }
  h2 { margin: 0 0 10px; font-size: 16px; font-weight: 500; }
  h3 { margin: 14px 0 4px; font-size: 13px; font-weight: 500; color: var(--secondary-text-color); }
  h2 + h3 { margin-top: 0; }
  p { margin: 0; }
  .soft { color: var(--secondary-text-color); font-size: 13px; }
  .big { font-size: 18px; line-height: 1.55; }
  form.line { display: flex; gap: 8px; }
  input, select, textarea { font: inherit; color: inherit; background: var(--primary-background-color);
    border: 1px solid var(--divider-color); border-radius: 10px; padding: 9px 12px; }
  .line input { flex: 1; min-width: 0; font-size: 17px; padding: 12px 16px; }
  textarea { display: block; width: 100%; margin: 6px 0 8px; resize: vertical; min-height: 64px; }
  input:focus-visible, select:focus-visible, textarea:focus-visible, button:focus-visible {
    outline: 2px solid var(--primary-color); outline-offset: 1px; }
  button { font: inherit; font-weight: 500; cursor: pointer; border: 0; border-radius: 18px;
    min-height: 36px; padding: 6px 14px; background: none; color: var(--primary-color); }
  button:hover { background: color-mix(in srgb, var(--primary-color) 10%, transparent); }
  button.main { background: var(--primary-color); color: var(--text-primary-color, #fff); }
  button.main:hover { filter: brightness(1.08); }
  button.chip { display: inline-flex; align-items: center; gap: 5px; font-weight: 400; font-size: 13px; min-height: 30px; padding: 3px 12px;
    border: 1px solid var(--divider-color); color: var(--primary-text-color); }
  .chip ha-icon { --mdc-icon-size: 16px; display: inline-flex; }
  button.idea { text-align: start; border-radius: 14px; padding: 6px 12px; line-height: 1.4; }
  button.icon { padding: 6px; min-width: 36px; }
  button[disabled] { opacity: .5; cursor: default; }
  .row { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
  .top { margin-top: 12px; }
  .item { display: grid; grid-template-columns: 26px minmax(0, 1fr) auto; gap: 4px 12px;
    padding: 9px 0; align-items: start; }
  .item + .item { border-top: 1px solid var(--divider-color); }
  .item ha-icon { color: var(--secondary-text-color); --mdc-icon-size: 22px; }
  .item b { font-weight: 500; }
  .when { white-space: nowrap; }
  .tag { display: inline-block; font-size: 12px; font-weight: 500; padding: 1px 8px;
    border-radius: 9px; margin-right: 6px; color: var(--primary-color);
    background: color-mix(in srgb, var(--primary-color) 14%, transparent); }
  .note { border-radius: 10px; padding: 10px 14px; margin-bottom: 16px;
    background: color-mix(in srgb, var(--warning-color, #ffa600) 18%, transparent); }
  .alert { margin-top: 4px; color: var(--error-color, #db4437); }
  .result { color: var(--success-color, #43a047); }
  .result.alert { margin: 0; color: var(--error-color, #db4437); }
  .field { display: grid; gap: 4px; margin-top: 12px; }
  .scenario { display: grid; gap: 8px; margin: 10px 0; }
  .scenario + .scenario { border-top: 1px solid var(--divider-color); padding-top: 14px; }
  .scenario select { width: 100%; }
  .scenario input { width: 110px; }
  .days { display: flex; flex-wrap: wrap; gap: 6px; }
  .days button[aria-pressed="true"] { background: var(--primary-color); border-color: transparent;
    color: var(--text-primary-color, #fff); }
  label.check { display: flex; align-items: center; gap: 8px; padding: 3px 0; cursor: pointer; }
  input[type="checkbox"] { width: 18px; height: 18px; accent-color: var(--primary-color); }
  .places { max-height: 190px; overflow: auto; }
  .closed .columns, .closed .ask { display: none; }
  .foot { margin-top: 20px; justify-content: center; text-align: center; }
  ul { margin: 4px 0 0; padding-left: 20px; }
  @media (max-width: 860px) {
    .columns { grid-template-columns: minmax(0, 1fr); }
    main { padding: 12px 8px 40px; }
    section { padding: 16px; }
  }
`;

/** Create an element. Texts are added as texts, whatever they hold. */
function h(tag, props = {}, ...children) {
  const element = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (value === undefined || value === null || value === false) continue;
    if (key.startsWith("on")) element.addEventListener(key.slice(2), value);
    else if (key === "class") element.className = value;
    else if (key in element && typeof value !== "string") element[key] = value;
    else element.setAttribute(key, value === true ? "" : value);
  }
  element.append(...children.flat().filter((child) => child || child === 0));
  return element;
}

const icon = (name) => h("ha-icon", { icon: name });

/** Is every needed choice made? The browser points at the first one that is missing. */
const complete = (form) =>
  [...form.querySelectorAll(":required")].every((field) => field.reportValidity());

class VigimailPage extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._chosen = 0;
    this._parts = {};
    this._again = () => {
      clearTimeout(this._retry);
      this._retry = setTimeout(() => this.isConnected && this._subscribe(), 3000);
    };
    /** Scenarios to link to the watches that are starting. */
    this._links = new Map();
  }

  set hass(hass) {
    const first = !this._hass;
    const again = this._hass && this._hass.connection !== hass.connection;
    this._hass = hass;
    if (first || again) this._subscribe();
  }

  set narrow(narrow) {
    this._narrow = narrow;
    if (this._parts.menu) this._parts.menu.hidden = !narrow;
  }

  connectedCallback() {
    if (this._hass && !this._stop) this._subscribe();
  }

  disconnectedCallback() {
    clearTimeout(this._retry);
    this._connection?.removeEventListener("ready", this._again);
    this._connection = undefined;
    this._stop?.then((stop) => stop()).catch(() => {});
    this._stop = undefined;
  }

  // ------------------------------------------------------------------------ the server

  _subscribe() {
    const { connection, language } = this._hass;
    clearTimeout(this._retry);
    if (this._connection !== connection) {
      this._connection?.removeEventListener("ready", this._again);
      connection.addEventListener("ready", this._again);
      this._connection = connection;
    }
    this._stop?.then((stop) => stop()).catch(() => {});
    this._stop = connection.subscribeMessage((data) => this._receive(data), {
      type: "vigimail/page",
      language,
    });
    // Home Assistant may be back before Vigimail
    this._stop.catch(() => this._again());
  }

  _receive(data) {
    if (data.texts) this._texts = data.texts;
    this._data = data;
    if (!this._parts.main) this._build();
    this._refresh();
    this._linkStarted();
  }

  _send(command, details = {}) {
    return this._hass.connection.sendMessagePromise({
      type: `vigimail/${command}`,
      mailbox: this._box.id,
      ...details,
    });
  }

  get _box() {
    return this._data.mailboxes[this._chosen] ?? this._data.mailboxes[0];
  }

  // --------------------------------------------------------------------------- the words

  t(key, values = {}) {
    // {count:email|emails} takes the first word when `count` is 1
    let text = (this._texts[key] ?? key).replace(
      /\{(\w+):([^|}]*)\|([^}]*)\}/g,
      (_, name, one, many) => (Number(values[name]) === 1 ? one : many),
    );
    for (const [name, value] of Object.entries(values)) text = text.replaceAll(`{${name}}`, value);
    return text;
  }

  _problem(error) {
    if (error?.code === "ai_spent")
      return this.t("error_ai_spent", { time: this._moment(error.message) });
    const known = ["ai_missing", "ai_down", "mailbox", "not_ready"].includes(error?.code);
    return this.t(known ? `error_${error.code}` : "error_failed", {
      error: error?.body?.message || error?.message || error?.code || "",
    });
  }

  _day(day, inside = false) {
    const [year, month, number] = day.split("-").map(Number);
    const date = new Date(year, month - 1, number);
    const [y, m, d] = this._data.today.split("-").map(Number);
    const away = Math.round((date - new Date(y, m - 1, d)) / 86400000);
    if (away <= 1) {
      const word = this.t(away === 1 ? "tomorrow" : "today");
      return inside ? word.charAt(0).toLowerCase() + word.slice(1) : word;
    }
    const text = date.toLocaleDateString(this._hass.language, {
      weekday: "long",
      day: "numeric",
      month: "long",
      ...(year !== y && { year: "numeric" }),
    });
    return inside ? text : text.charAt(0).toUpperCase() + text.slice(1);
  }

  _hour(moment) {
    return new Date(moment).toLocaleTimeString(this._hass.language, {
      hour: this._data.twelve_hours ? "numeric" : "2-digit",
      minute: "2-digit",
      hour12: this._data.twelve_hours,
    });
  }

  /** Write the hour, with the day when it is another one. */
  _moment(moment) {
    const written = new Date(moment).toLocaleDateString("en-CA");
    if (written === this._data.today) return this._hour(moment);
    const day = new Date(moment).toLocaleDateString(this._hass.language, { weekday: "long" });
    return `${day}, ${this._hour(moment)}`;
  }

  // ------------------------------------------------------------------------- the page

  _build() {
    const parts = this._parts;
    parts.menu = h(
      "button",
      {
        class: "icon",
        "aria-label": "Menu",
        hidden: !this._narrow,
        onclick: () =>
          this.dispatchEvent(new CustomEvent("hass-toggle-menu", { bubbles: true, composed: true })),
      },
      icon("mdi:menu"),
    );
    parts.choice = h("select", {
      "aria-label": this.t("mailbox"),
      onchange: (event) => {
        this._chosen = event.target.selectedIndex;
        this._closeAll();
        this._refresh();
      },
    });
    for (const name of ["warning", "invite", "day", "waiting", "agenda", "news", "watches", "foot"])
      parts[name] = h("section");
    parts.warning.className = "note";
    parts.foot = h("div", { class: "row soft foot" });
    parts.main = h(
      "main",
      {},
      parts.warning,
      this._buildAsk(),
      h(
        "div",
        { class: "columns" },
        h("div", { class: "column" }, parts.invite, parts.day, parts.waiting, parts.agenda),
        h("div", { class: "column" }, parts.watches, parts.news),
      ),
      parts.foot,
    );
    this._buildWatches();
    this.shadowRoot.replaceChildren(
      h("style", {}, STYLE),
      h(
        "div",
        { class: "bar" },
        parts.menu,
        h("h1", {}, "Vigimail"),
        parts.choice,
        h(
          "button",
          {
            class: "icon",
            "aria-label": this.t("settings"),
            title: this.t("settings"),
            onclick: () => this._go("/config/integrations/integration/vigimail"),
          },
          icon("mdi:cog-outline"),
        ),
      ),
      parts.main,
    );
  }

  _go(path) {
    history.pushState(null, "", path);
    window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
  }

  _closeAll() {
    this._settling = false;
    this._linking = undefined;
    this._parts.answer.replaceChildren();
    this._parts.proposal.replaceChildren();
  }

  _refresh() {
    const { choice, main } = this._parts;
    const boxes = this._data.mailboxes;
    if (!boxes.length) return;
    choice.hidden = boxes.length < 2;
    choice.replaceChildren(...boxes.map((box) => h("option", {}, box.title)));
    choice.selectedIndex = Math.min(this._chosen, boxes.length - 1);
    main.classList.toggle("closed", !this._box.ready);
    this._showWarning();
    if (!this._box.ready) return;
    this._showInvitation();
    this._showDay();
    this._showWaiting();
    this._showAgenda();
    this._showNews();
    this._showWatches();
    this._showVoice();
    this._showFoot();
  }

  _showWarning() {
    const box = this._box;
    let text = "";
    if (!box.ready) text = this.t("closed", { mailbox: box.title, reason: box.reason ?? "" });
    else if (!box.connected) text = this.t("offline");
    else if (box.ai_back) text = this.t("ai_spent", { time: this._moment(box.ai_back) });
    else if (box.ai_problem) text = this.t("ai_problem", { error: box.ai_problem });
    else if (box.requests >= box.limit) text = this.t("limit", { limit: box.limit });
    this._parts.warning.hidden = !text;
    this._parts.warning.replaceChildren(text);
  }

  // ------------------------------------------------------------------------ a question

  _buildAsk() {
    const parts = this._parts;
    parts.question = h("input", {
      type: "text",
      maxlength: "500",
      placeholder: this.t("ask_placeholder"),
      "aria-label": this.t("ask_title"),
      enterkeyhint: "search",
    });
    parts.askGo = h("button", { class: "main", type: "submit" }, this.t("ask_go"));
    parts.answer = h("div", { "aria-live": "polite" });
    parts.voice = h("div", { class: "top soft" });
    const ask = (event) => {
      event?.preventDefault();
      this._ask(parts.question.value.trim());
    };
    return h(
      "section",
      { class: "ask" },
      h("form", { class: "line", onsubmit: ask }, parts.question, parts.askGo),
      parts.answer,
      h(
        "div",
        { class: "row top" },
        this._texts.ask_examples.map((example) =>
          h(
            "button",
            {
              class: "chip",
              onclick: () => {
                parts.question.value = example;
                ask();
              },
            },
            example,
          ),
        ),
      ),
      parts.voice,
    );
  }

  async _ask(question) {
    const { answer, askGo } = this._parts;
    if (question.length < 2 || askGo.disabled) return;
    askGo.disabled = true;
    answer.replaceChildren(h("p", { class: "top soft" }, this.t("ask_busy")));
    try {
      const reply = await this._send("ask", { question, language: this._hass.language });
      answer.replaceChildren(
        h("p", { class: "top big" }, reply.text),
        ...reply.sources.map((source) => h("p", { class: "soft" }, source)),
      );
    } catch (error) {
      answer.replaceChildren(h("p", { class: "top" }, this._problem(error)));
    } finally {
      askGo.disabled = false;
    }
  }

  _showVoice() {
    const { voice } = this._box;
    this._parts.voice.replaceChildren(
      h(
        "label",
        { class: "check" },
        h("input", {
          type: "checkbox",
          checked: voice,
          onchange: (event) => this._settle({ voice: event.target.checked }),
        }),
        this.t("voice_on"),
      ),
      voice ? h("p", {}, this.t("voice_hint")) : "",
    );
  }

  _settle(settings) {
    return this._send("settings", { settings });
  }

  // -------------------------------------------------------------------------- the day

  _follow(event, tip) {
    if (tip.link) return this._go(tip.link);
    return this._during(event, async () => {
      if (Object.keys(tip.settings).length) return this._settle(tip.settings);
      const { link } = await this._send("add_ai");
      if (link) this._go(link);
    });
  }

  _showInvitation() {
    const { invite } = this._parts;
    const box = this._box;
    if (!box.ai) {
      const add = "/config/integrations/dashboard/add?domain=";
      invite.replaceChildren(
        h("h2", {}, this.t("ai_title")),
        h("p", {}, this.t("ai_text")),
        h(
          "div",
          { class: "row top" },
          h(
            "button",
            {
              class: "main",
              onclick: () => this._go(`${add}google_generative_ai_conversation`),
            },
            this.t("ai_gemini"),
          ),
          h("button", { onclick: () => this._go(`${add}ollama`) }, this.t("ai_ollama")),
        ),
      );
    } else if (!box.read_all) {
      invite.replaceChildren(
        h("h2", {}, this.t("read_title")),
        h("p", {}, this.t("read_text", { ai: box.ai })),
        h(
          "button",
          { class: "main top", onclick: () => this._settle({ read_all: true }) },
          this.t("read_on"),
        ),
      );
    } else if (box.tip) {
      invite.replaceChildren(
        h("h2", {}, this.t("tip_title")),
        h("p", {}, box.tip.text),
        h(
          "div",
          { class: "row top" },
          h(
            "button",
            { class: "main", onclick: (event) => this._follow(event, box.tip) },
            box.tip.go,
          ),
          h("button", { onclick: () => this._send("hush") }, this.t("tip_later")),
        ),
      );
    } else invite.replaceChildren();
    invite.hidden = !invite.childNodes.length;
  }

  _showDay() {
    const { day } = this._parts;
    const { morning, next, reading, read_all: readAll } = this._box;
    if (this._settling) return;
    day.hidden = !readAll;
    if (!readAll) return;
    const names = new Map(this._data.speakers.map((speaker) => [speaker.id, speaker.name]));
    const places = morning.targets.map((id) => names.get(id) ?? id).join(", ");
    let habit = this.t("morning_off");
    if (morning.on && places) {
      habit = this.t(morning.days.length === 7 ? "morning_daily" : "morning_some", {
        time: morning.at,
        places,
        days: morning.days.map((number) => this._weekday(number, "long")).join(", "),
      });
      if (morning.motion) habit += ` ${this.t("morning_motion")}`;
    }
    day.replaceChildren(
      h("h2", {}, this.t("day_title")),
      h("p", { class: "big" }, morning.text || this.t(reading ? "day_soon" : "day_empty")),
      reading ? h("p", { class: "soft" }, this.t("reading", { count: reading })) : "",
      next ? h("p", { class: "soft" }, this.t("next", { time: this._hour(next) })) : "",
      h(
        "div",
        { class: "row top" },
        morning.text &&
          h("button", { class: "main", onclick: (event) => this._say(event) }, this.t("listen")),
        h("button", { onclick: (event) => this._write(event) }, this.t("refresh")),
        morning.written &&
          h("span", { class: "soft" }, this.t("written", { time: this._moment(morning.written) })),
      ),
      h(
        "div",
        { class: "row top soft" },
        h("span", {}, habit),
        h(
          "button",
          {
            class: "chip",
            onclick: () => {
              this._settling = true;
              this._showHabit();
            },
          },
          this.t(morning.on ? "change" : "choose"),
        ),
      ),
    );
  }

  async _during(event, work) {
    const button = event.currentTarget;
    button.disabled = true;
    button.parentElement.querySelectorAll(".result").forEach((old) => old.remove());
    const tell = (...parts) => button.parentElement?.append(...parts);
    try {
      await work();
      tell(h("span", { class: "result", title: this.t("done") }, icon("mdi:check")));
    } catch (error) {
      tell(h("span", { class: "result alert" }, this._problem(error)));
    } finally {
      button.disabled = false;
    }
  }

  _write(event) {
    return this._during(event, () => this._send("morning", { say: null }));
  }

  _say(event) {
    const { targets } = this._box.morning;
    if (!targets.length) {
      this._settling = true;
      this._showHabit();
      return undefined;
    }
    return this._during(event, () => this._send("morning", { say: targets }));
  }

  _weekday(number, length) {
    // 2024 began on a Monday
    return new Date(2024, 0, 1 + number).toLocaleDateString(this._hass.language, {
      weekday: length,
    });
  }

  _showHabit() {
    const { day } = this._parts;
    const { morning } = this._box;
    const { speakers, sensors } = this._data;
    const days = new Set(morning.days);
    const places = new Set(morning.targets);
    const on = h("input", { type: "checkbox", checked: morning.on || !morning.targets.length });
    const time = h("input", { type: "time", value: morning.at, required: true });
    time.value = morning.at;
    const motion = h(
      "select",
      {},
      h("option", { value: "" }, this.t("form_nobody")),
      sensors.map((sensor) => h("option", { value: sensor.id }, sensor.name)),
    );
    motion.value = morning.motion ?? "";
    const error = h("p", { class: "alert", "aria-live": "polite" });
    const close = () => {
      this._settling = false;
      this._showDay();
    };
    const toggle = (set, value, wanted) => (wanted ? set.add(value) : set.delete(value));
    const save = async (event) => {
      event.preventDefault();
      if (on.checked && !places.size) {
        error.replaceChildren(this.t("form_where"));
        return;
      }
      const chosen = {
        on: on.checked,
        at: time.value || "07:30",
        days: [...days].sort(),
        targets: [...places],
        motion: motion.value || null,
      };
      try {
        await this._settle({ morning: chosen });
        this._box.morning = { ...this._box.morning, ...chosen };
        close();
      } catch (problem) {
        error.replaceChildren(this._problem(problem));
      }
    };
    day.replaceChildren(
      h("h2", {}, this.t("form_title")),
      h(
        "form",
        { onsubmit: save },
        h("label", { class: "check" }, on, this.t("form_on")),
        h("label", { class: "field" }, h("span", { class: "soft" }, this.t("form_time")), time),
        h(
          "div",
          { class: "field" },
          h("span", { class: "soft" }, this.t("form_days")),
          h(
            "div",
            { class: "days" },
            [0, 1, 2, 3, 4, 5, 6].map((number) =>
              h(
                "button",
                {
                  type: "button",
                  class: "chip",
                  "aria-pressed": String(days.has(number)),
                  "aria-label": this._weekday(number, "long"),
                  onclick: (event) => {
                    const wanted = !days.has(number);
                    toggle(days, number, wanted);
                    event.currentTarget.setAttribute("aria-pressed", String(wanted));
                  },
                },
                this._weekday(number, "short"),
              ),
            ),
          ),
        ),
        h(
          "div",
          { class: "field" },
          h("span", { class: "soft" }, this.t("form_places")),
          speakers.length
            ? h(
                "div",
                { class: "places" },
                speakers.map((speaker) =>
                  h(
                    "label",
                    { class: "check" },
                    h("input", {
                      type: "checkbox",
                      checked: places.has(speaker.id),
                      onchange: (event) => {
                        toggle(places, speaker.id, event.target.checked);
                        error.replaceChildren();
                      },
                    }),
                    speaker.name,
                  ),
                ),
              )
            : h("p", {}, this.t("no_speaker")),
        ),
        h("label", { class: "field" }, h("span", { class: "soft" }, this.t("form_motion")), motion),
        h("p", { class: "soft top" }, this.t("silent")),
        error,
        h(
          "div",
          { class: "row top" },
          h("button", { class: "main", type: "submit" }, this.t("save")),
          h("button", { type: "button", onclick: close }, this.t("cancel")),
        ),
      ),
    );
  }

  // ------------------------------------------------------------------------- the emails

  _note(note, ...more) {
    return h(
      "div",
      { class: "item" },
      icon(TOPICS[note.topic] ?? "mdi:email-outline"),
      h(
        "div",
        {},
        h("div", {}, note.need !== "know" && this._need(note), note.summary),
        h("div", { class: "soft" }, [note.sender, note.amount].filter(Boolean).join(" · ")),
      ),
      ...more,
    );
  }

  _need(note) {
    return h("span", { class: "tag" }, this.t(`need_${note.need}`));
  }

  _showWaiting() {
    const { waiting } = this._parts;
    const notes = this._box.waiting;
    waiting.hidden = !notes.length;
    waiting.replaceChildren(
      h("h2", {}, this.t("waiting_title")),
      ...notes.map((note) =>
        this._note(
          note,
          h(
            "button",
            {
              class: "icon",
              title: this.t("done"),
              "aria-label": `${this.t("done")}: ${note.summary}`,
              onclick: () => this._send("done", { mail: note.mail }),
            },
            icon("mdi:check"),
          ),
        ),
      ),
    );
  }

  _showAgenda() {
    const { agenda } = this._parts;
    const box = this._box;
    // Nothing to say yet while the first emails are read
    agenda.hidden = !box.agenda.length && (!box.read_all || !box.morning.text);
    const parts = [h("h2", {}, this.t("agenda_title"))];
    let last;
    for (const moment of box.agenda) {
      const day = this._day(moment.day);
      if (day !== last) parts.push(h("h3", {}, day));
      last = day;
      const until =
        moment.until && this.t("until", { day: this._day(moment.until.slice(0, 10), true) });
      parts.push(
        h(
          "div",
          { class: "item" },
          icon(TOPICS[moment.topic] ?? "mdi:calendar-blank-outline"),
          h(
            "div",
            {},
            h("b", {}, moment.label),
            h("div", { class: "soft" }, [until, moment.details].filter(Boolean).join(" · ")),
          ),
          h("span", { class: "when" }, moment.hours || this.t("all_day")),
        ),
      );
    }
    if (!box.agenda.length) parts.push(h("p", { class: "soft" }, this.t("agenda_empty")));
    agenda.replaceChildren(...parts);
  }

  _showNews() {
    const { news } = this._parts;
    const notes = this._box.news;
    news.hidden = !notes.length;
    news.replaceChildren(h("h2", {}, this.t("news_title")), ...notes.map((note) => this._note(note)));
  }

  // ------------------------------------------------------------------------- the watches

  _buildWatches() {
    const parts = this._parts;
    parts.request = h("textarea", {
      maxlength: "1500",
      rows: "2",
      placeholder: this.t("watch_placeholder"),
      "aria-label": this.t("watches_title"),
    });
    parts.watchGo = h("button", { class: "main", type: "submit" }, this.t("watch_add"));
    parts.proposal = h("div", { "aria-live": "polite" });
    parts.list = h("div");
    parts.ideas = h("div", { class: "row top" });
    parts.watches.append(
      h("h2", {}, this.t("watches_title")),
      parts.list,
      h(
        "form",
        {
          class: "top",
          onsubmit: (event) => {
            event.preventDefault();
            this._propose(parts.request.value.trim());
          },
        },
        h("p", { class: "soft" }, this.t("watches_text")),
        parts.request,
        h(
          "div",
          { class: "row" },
          parts.watchGo,
          h("button", { type: "button", onclick: () => this._inspire() }, this.t("watch_ideas")),
        ),
        parts.ideas,
      ),
      parts.proposal,
    );
  }

  /** Show what other people ask for. */
  _inspire() {
    const { ideas, request } = this._parts;
    if (ideas.childNodes.length) {
      ideas.replaceChildren();
      return;
    }
    ideas.replaceChildren(
      ...this._texts.watch_examples.map((example) =>
        h(
          "button",
          {
            type: "button",
            class: "chip idea",
            onclick: () => {
              request.value = example;
              request.focus();
              ideas.replaceChildren();
            },
          },
          example,
        ),
      ),
    );
  }

  _showWatches() {
    this._parts.list.replaceChildren(
      ...this._box.watches.map((watch) =>
        h(
          "div",
          { class: "item" },
          icon(KINDS[watch.kind]),
          h(
            "div",
            {},
            h("b", {}, watch.name),
            watch.line && h("div", { class: "soft" }, watch.line),
            watch.alert &&
              h(
                "div",
                { class: "alert" },
                `${watch.alert} `,
                h(
                  "button",
                  { class: "chip", onclick: () => this._send("dismiss", { watch: watch.id }) },
                  this.t("dismiss"),
                ),
              ),
            this._scenarios(watch),
          ),
          h(
            "button",
            {
              class: "icon",
              title: this.t("watch_delete"),
              "aria-label": `${this.t("watch_delete")}: ${watch.name}`,
              onclick: (event) => this._sure(event.currentTarget, watch),
            },
            icon("mdi:delete-outline"),
          ),
        ),
      ),
    );
  }

  /** Ask before deleting, without a dialog. */
  _sure(button, watch) {
    button.replaceWith(
      h(
        "span",
        { class: "row" },
        h(
          "button",
          { class: "main", onclick: (event) => this._during(event, () => this._remove(watch)) },
          this.t("watch_delete"),
        ),
        h("button", { onclick: () => this._showWatches() }, this.t("cancel")),
      ),
    );
  }

  async _remove(watch) {
    for (const { id, ours } of watch.automations)
      if (ours) await this._hass.callApi("DELETE", `config/automation/config/${id}`);
    await this._send("remove", { watch: watch.id });
  }

  // ----------------------------------------------------------------------- the scenarios

  /** Show what the home does about a watch, and how to add something. */
  _scenarios(watch) {
    if (this._linking?.watch === watch.id) return this._linking.form;
    return h(
      "div",
      { class: "row top" },
      watch.automations.map(({ id, name }) =>
        h(
          "button",
          {
            class: "chip",
            title: this.t("then_edit"),
            disabled: !id,
            onclick: () => this._go(`/config/automation/edit/${id}`),
          },
          icon("mdi:play-circle-outline"),
          name,
        ),
      ),
      watch.whens.length > 0 &&
        h(
          "button",
          {
            class: "chip",
            title: this.t("then_add"),
            onclick: (event) => this._during(event, () => this._openLink(watch)),
          },
          icon("mdi:plus"),
          watch.automations.length ? "" : this.t("then_add"),
        ),
    );
  }

  async _openLink(watch) {
    const { offers } = await this._send("offers");
    const choice = { what: "", when: watch.whens[0], minutes: 15, limit: 0 };
    const close = () => {
      this._linking = undefined;
      this._showWatches();
    };
    const save = async () => {
      await this._link(watch.id, choice);
      close();
    };
    const go = h(
      "button",
      { class: "main", onclick: (event) => complete(form) && this._during(event, save) },
      this.t("save"),
    );
    const form = h(
      "div",
      {},
      this._choose(watch, choice, offers, true),
      h("p", { class: "soft" }, this.t("then_safe")),
      h("div", { class: "row top" }, go, h("button", { onclick: close }, this.t("cancel"))),
    );
    this._linking = { watch: watch.id, form };
    this._showWatches();
  }

  /** Choose when to act and what to do. The choice is kept up to date. */
  _choose({ whens, kind }, choice, offers, needed = false) {
    if (!offers.length) return h("p", { class: "soft top" }, this.t("then_none"));
    const list = (key, options, none) =>
      h(
        "select",
        { "aria-label": this.t(key) },
        none && h("option", { value: "" }, this.t(none)),
        options.map(([value, text]) => h("option", { value }, text)),
      );
    const when = list(
      "then_title",
      whens.map((one) => [one, this.t(one === "now" ? `then_now_${kind}` : `then_${one}`)]),
    );
    const minutes = h("input", { type: "number", min: "1", max: "2880" });
    const notice = h("label", { class: "row" }, minutes, this.t("then_minutes"));
    const limit = h("input", { type: "number", step: "any" });
    const sensor = list(
      "then_sensor",
      this._data.sensors.map(({ id, name }) => [id, name]),
      "then_sensor",
    );
    const word = list(
      "then_add",
      offers.map((offer) => [offer.word, this.t(`then_${offer.word}`)]),
      "then_choose",
    );
    const what = list("then_which", []);
    const color = list("then_color", Object.entries(this._texts.colors), "then_color");
    const degrees = h("input", { type: "number" });
    const warmth = h("label", { class: "row" }, degrees, "°");
    const back = h("input", { type: "checkbox", checked: Boolean(choice.back) });
    const until = h("span");
    const after = h("label", { class: "check" }, back, until);
    const place = (one) => one.split(":").pop();
    const offered = () => offers.find((offer) => offer.word === word.value)?.options ?? [];

    /** Show what can do that. The same device stays chosen when it can. */
    const fill = () => {
      const options = offered();
      const same = options.find((one) => choice.what && place(one.what) === place(choice.what));
      what.replaceChildren(
        options.length > 1 ? h("option", { value: "" }, this.t("then_which")) : "",
        ...options.map((one) => h("option", { value: one.what }, one.name)),
      );
      what.value = (same ?? (options.length === 1 && options[0]) ?? {}).what ?? "";
      const [least, most, step, now] = same?.degrees ?? [];
      Object.assign(degrees, { min: least ?? "", max: most ?? "", step: step ?? "any" });
      degrees.value = choice.degrees ?? now ?? "";
    };
    const read = () => {
      const one = offered().find((option) => option.what === what.value) ?? {};
      const byAlert = kind !== "dates" && ["now", "above", "below"].includes(when.value);
      notice.hidden = !["before", "before_end"].includes(when.value);
      limit.hidden = !["above", "below"].includes(when.value);
      sensor.hidden = when.value !== "passing";
      what.hidden = !word.value;
      const acts = Boolean(word.value);
      for (const field of [sensor, limit, what]) field.required = acts && !field.hidden;
      color.hidden = !one.color;
      warmth.hidden = !one.degrees;
      after.hidden = !one.back || ["before_end", "end", "passing"].includes(when.value);
      until.textContent = this.t(byAlert ? "then_back_seen" : "then_back_over");
      Object.assign(choice, {
        when: when.value,
        minutes: Math.max(1, Number.parseInt(minutes.value, 10) || 15),
        limit: Number.parseFloat(limit.value) || 0,
        sensor: sensor.hidden ? "" : sensor.value,
        what: what.value,
        color: one.color ? color.value : "",
        degrees: (one.degrees && Number.parseFloat(degrees.value)) || null,
        back: !after.hidden && back.checked,
      });
    };
    when.value = whens.includes(choice.when) ? choice.when : whens[0];
    minutes.value = choice.minutes;
    limit.value = choice.limit || "";
    sensor.value = this._data.sensors.some(({ id }) => id === choice.sensor) ? choice.sensor : "";
    const known = offers.find(({ options }) => options.some((one) => one.what === choice.what));
    word.value = known?.word ?? "";
    word.required = needed;
    color.value = choice.color ?? "";
    fill();
    read();
    word.addEventListener("change", fill);
    what.addEventListener("change", () => {
      choice.what = what.value;
      choice.degrees = null;
      fill();
    });
    const parts = [when, sensor, notice, limit, word, what, color, warmth, after];
    const form = h("div", { class: "scenario" }, parts);
    form.addEventListener("change", read);
    form.addEventListener("input", read);
    return form;
  }

  /** Save an automation the way the editor of Home Assistant does. */
  async _link(watch, choice) {
    const { id, config } = await this._send("automation", { watch, ...choice });
    await this._hass.callApi("POST", `config/automation/config/${id}`, config);
  }

  /** Link the scenarios of the watches that have started. */
  async _linkStarted() {
    for (const watch of this._box?.watches ?? []) {
      const choices = this._links.get(watch.id) ?? [];
      const ready = choices.filter(({ when }) => watch.whens.includes(when));
      if (!ready.length) continue;
      const waiting = choices.filter((choice) => !ready.includes(choice));
      if (waiting.length) this._links.set(watch.id, waiting);
      else this._links.delete(watch.id);
      try {
        for (const choice of ready) await this._link(watch.id, choice);
      } catch (error) {
        this._parts.proposal.replaceChildren(h("p", { class: "alert" }, this._problem(error)));
      }
    }
  }

  async _propose(request) {
    const { proposal, request: field, watchGo } = this._parts;
    if (request.length < 3 || watchGo.disabled) return;
    watchGo.disabled = true;
    proposal.replaceChildren(h("p", { class: "top soft" }, this.t("watch_busy")));
    const clear = () => proposal.replaceChildren();
    try {
      const found = await this._send("propose", { request });
      const usual = { minutes: 15, limit: 0, what: "", when: found.whens[0] };
      const choices = found.actions.map((action) => ({ ...usual, ...action }));
      const scenarios = h("div");
      const add = (choice) => scenarios.append(this._choose(found, choice, found.offers));
      choices.forEach(add);
      const more = h(
        "button",
        {
          class: "chip top",
          onclick: () => {
            choices.push({ ...usual });
            add(choices.at(-1));
          },
        },
        icon("mdi:plus"),
        this.t("then_add"),
      );
      proposal.replaceChildren(
        h("h2", { class: "top" }, found.name),
        h("p", {}, found.plan),
        h("h3", { class: "top" }, found.count ? this.t("watch_found", { count: found.count }) : ""),
        found.count
          ? h("ul", {}, found.emails.map((email) => h("li", {}, email)))
          : h("p", { class: "soft" }, this.t("watch_none")),
        found.words.length
          ? h("p", { class: "soft top" }, this.t("watch_words", { words: found.words.join(", ") }))
          : "",
        found.reading.length ? h("h3", {}, this.t("watch_last")) : "",
        ...found.reading.map((line) => h("p", {}, line)),
        h("h3", { class: "top" }, this.t("then_title")),
        found.then && !choices.some(({ what }) => what)
          ? h("p", { class: "soft" }, this.t("then_missing", { asked: found.then }))
          : "",
        scenarios,
        more,
        h("p", { class: "soft top" }, this.t("then_safe")),
        h(
          "div",
          { class: "row top" },
          h(
            "button",
            {
              class: "main",
              onclick: (event) =>
                complete(scenarios) &&
                this._during(event, async () => {
                  const { watch } = await this._send("start", { proposal: found.id });
                  this._links.set(watch, choices.filter(({ what }) => what));
                  field.value = "";
                  clear();
                }),
            },
            this.t("watch_start"),
          ),
          h("button", { onclick: clear }, this.t("cancel")),
        ),
      );
    } catch (error) {
      proposal.replaceChildren(h("p", { class: "top" }, this._problem(error)));
    } finally {
      watchGo.disabled = false;
    }
  }

  _showFoot() {
    const box = this._box;
    this._parts.foot.replaceChildren(
      ...[
        box.checked && this.t("checked", { time: this._hour(box.checked) }),
        box.ai && this.t("foot", { ai: box.ai, requests: box.requests, limit: box.limit }),
      ]
        .filter(Boolean)
        .map((text) => h("span", {}, text)),
    );
  }
}

customElements.define("vigimail-page", VigimailPage);
