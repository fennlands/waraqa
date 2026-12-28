// Draws a page from its <template>, and again whenever something changes.
// In a template: {{ value }}, <sc-if value>, <sc-for list as>, and onClick, onChange, onBlur, onKeyDown.
"use strict";
const EVENTS = {onclick: "click", onchange: "input", onblur: "focusout", onkeydown: "keydown"};

class Page {
  constructor(data) { this.data = data; this.state = {}; }
  setState(patch) {
    Object.assign(this.state, typeof patch === "function" ? patch(this.state) : patch);
    if (!this.due) { this.due = true; queueMicrotask(() => { this.due = false; this.draw(); }); }
  }
  start() {
    this.template = document.querySelector("template").content;
    this.root = document.getElementById("app");
    this.draw();
  }
  draw() {
    const next = document.createDocumentFragment();
    build(this.template, this.renderVals(), "", next);
    settle(this.root, [...next.childNodes]);
  }
}

const read = (path, vals) => path.split(".").reduce((v, k) => (v === undefined || v === null ? undefined : v[k]), vals);
const HOLE = /\{\{\s*([\w.]+)\s*\}\}/g;
const fill = (text, vals) => text.replace(HOLE, (_, path) => { const v = read(path, vals); return v === undefined || v === null ? "" : v; });

function build(from, vals, key, into) {
  for (const node of from.childNodes) {
    if (node.nodeType === 3) {
      const text = document.createTextNode(fill(node.data, vals));
      text.from = node; text.key = key; into.append(text);
    } else if (node.nodeType === 1) {
      const name = node.localName, value = () => read(node.getAttribute(name === "sc-if" ? "value" : "list").replace(/[{}\s]/g, ""), vals);
      if (name === "sc-if") { if (value()) build(node, vals, key, into); continue; }
      if (name === "sc-for") {
        (value() || []).forEach((item, i) => build(node, {...vals, [node.getAttribute("as")]: item}, key + "/" + i, into));
        continue;
      }
      const el = document.createElementNS(node.namespaceURI, name);
      el.from = node; el.key = key; el.on = {};
      for (const a of node.attributes) {
        const whole = /^\{\{\s*([\w.]+)\s*\}\}$/.exec(a.value), event = EVENTS[a.name.toLowerCase()];
        if (event) { el.on[event] = read(whole[1], vals); continue; }
        const v = whole ? read(whole[1], vals) : fill(a.value, vals);
        if (v !== undefined && v !== null && v !== false) el.setAttribute(a.name, v === true ? "" : v);
      }
      build(node, vals, key, el);
      into.append(el);
    }
  }
}

// Change what's on the page into what was just drawn, keeping every element that's still there, so that
// typing, focus and scrolling aren't disturbed.
function settle(live, wanted) {
  let at = live.firstChild;
  for (const want of wanted) {
    let have = at;
    while (have && !(have.from === want.from && have.key === want.key)) have = have.nextSibling;
    if (!have) { live.insertBefore(want, at); listen(want); continue; }
    if (have !== at) while (at !== have) { const gone = at; at = at.nextSibling; gone.remove(); }
    at = have.nextSibling;
    if (want.nodeType === 3) { if (have.data !== want.data) have.data = want.data; continue; }
    have.on = want.on;
    for (const a of [...have.attributes]) if (!want.hasAttribute(a.name) && !(a.name === "open" && have.localName === "details")) have.removeAttribute(a.name);
    for (const a of want.attributes) if (have.getAttribute(a.name) !== a.value) have.setAttribute(a.name, a.value);
    if ("value" in have && want.hasAttribute("value") && have.localName !== "button" && have.value !== want.getAttribute("value")
        && !(have.type === "number" && have.value === "" && have.validity.badInput)) have.value = want.getAttribute("value");
    if (have.type === "checkbox") have.checked = want.hasAttribute("checked");
    settle(have, [...want.childNodes]);
  }
  while (at) { const gone = at; at = at.nextSibling; gone.remove(); }
}

function listen(node) {
  if (node.nodeType !== 1) return;
  for (const event of Object.values(EVENTS)) if (node.on && node.on[event]) node.addEventListener(event, (e) => node.on[event] && node.on[event](e));
  node.childNodes.forEach(listen);
}

// Ask the app for something. Gives back its answer; {ok: false, problems: [...]} when it couldn't.
async function ask(path, body) {
  try {
    const r = await fetch(path, {method: "POST", body: JSON.stringify(body ?? {})});
    return await r.json();
  } catch (e) {
    return {ok: false, problems: ["Waraqa didn’t answer. Is it running?"]};
  }
}
const pressed = (x) => (x ? "true" : "false");
