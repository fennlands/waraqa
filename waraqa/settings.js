// What all the issues share.
class Settings extends Page {
  constructor(data) { super(data); const {zone, copies} = data; this.found = [...data.folders, ...(copies && !data.folders.some((f) => f.path === copies) ? [{path: copies, gone: true}] : [])]; this.state = {junk: data.junk.own, junkGone: data.junk.gone, junkIs: null, junkText: "", open: "", zone, copies, on: data.readeck, addr: "", key: "", user: data.user, name: data.user, guarded: data.guarded, pass: "", old: "", said: data.version.said, fresh: data.version.fresh}; if (data.version.busy) this.wait(); }
  changed() { return this.state.zone !== this.data.zone || this.state.copies !== this.data.copies || this.rejunk() || this.relogin(); }
  rejunk() { const same = (a, b) => JSON.stringify(a) === JSON.stringify(b); return !same(this.state.junk, this.data.junk.own) || !same(this.state.junkGone, this.data.junk.gone); }
  // What's in the box joins the list, in place of the one that was pressed. False when it can't.
  keepJunk() {
    const s = this.state, now = s.junkText.trim().replace(/\s+/g, " "), given = this.data.junk.given;
    if (s.junkIs === null || now === s.junkIs) { this.setState({junkIs: null, junkWrong: ""}); return true; }
    if (now.length < 4) { this.setState({open: "tr", junkWrong: "It needs at least 4 letters, or it could remove real sentences."}); return false; }
    const gone = given.includes(s.junkIs) ? [...s.junkGone, s.junkIs] : s.junkGone, back = given.find((x) => x.toLowerCase() === now.toLowerCase());
    const junk = s.junk.includes(s.junkIs) ? s.junk.map((x) => (x === s.junkIs ? now : x)) : [...s.junk, now];
    this.setState({junk: [...new Set(junk.filter((x) => x !== back))], junkGone: gone.filter((x) => x !== back), junkIs: null, junkText: "", junkWrong: ""}); return true;
  }
  // A new password, or only a new username for the one there is.
  relogin() { return !!this.state.pass || (this.state.guarded && !this.data.locked && this.state.name.trim() !== this.state.user); }
  async guard() {
    this.setState({passing: true, pwWrong: ""}); const r = await ask("/password", {on: true, user: this.state.name, old: this.state.old, password: this.state.pass});
    this.setState(r.ok ? {passing: false, guarded: true, user: r.user, name: r.user, pass: "", old: "", open: "", pwSaid: true} : {passing: false, pwWrong: r.problems.join(" "), open: "pw"});
  }
  // While it restarts there's nobody to ask, so the page waits for it to come back.
  wait() {
    let gone = false; this.state.said = "Updating. This page comes back when it’s ready."; this.state.fresh = null; this.state.checking = true;
    setInterval(async () => { try { const r = await (await fetch("/update", {cache: "no-store"})).json(); if (gone || !r.busy) { this.leaving = true; location.reload(); } } catch (e) { gone = true; } }, 3000);
  }
  renderVals() {
    const s = this.state, d = this.data, found = this.found, usable = found.filter((f) => f.ready || f.gone), where = found.find((f) => f.path === s.copies), flip = (k) => () => this.setState({open: s.open === k ? "" : k}), word = (k, other) => (s.open === k ? "Done" : other);
    return {
      saving: !!s.saving, wrong: s.wrong, cancel: () => { this.leaving = true; },
      save: async () => { if (!this.keepJunk()) return; this.setState({saving: true, wrong: ""}); if (this.relogin()) { await this.guard(); if (this.state.pwWrong) return this.setState({saving: false}); } const r = this.changed() ? await ask("/settings", {timezone: s.zone.trim(), copies: s.copies, ...(this.rejunk() ? {junk: this.state.junk, junk_gone: this.state.junkGone} : {})}) : {ok: true}; if (r.ok) { this.leaving = true; location.href = "/"; } else this.setState({saving: false, wrong: r.problems.join(" ")}); },
      tz: s.zone, setTz: (e) => this.setState({zone: e.target.value}), sum_tz: s.zone || "Not set", open_tz: s.open === "tz", word_tz: word("tz", "Change"), flip_tz: flip("tz"), zones: s.open === "tz" && Intl.supportedValuesOf ? Intl.supportedValuesOf("timeZone") : [],
      sum_tr: s.junk.length ? s.junk.length + " of your own" : s.junkGone.length < d.junk.given.length ? "The usual ones" : "Nothing", open_tr: s.open === "tr", word_tr: word("tr", "Change"), flip_tr: flip("tr"),
      junkOwn: s.junk.map((x) => ({label: x, pick: () => this.setState({junkIs: x, junkText: x, junkWrong: ""})})), junkGiven: d.junk.given.filter((x) => !s.junkGone.includes(x)).map((x) => ({label: x, pick: () => this.setState({junkIs: x, junkText: x, junkWrong: ""})})),
      junkGone: s.junkGone.map((x) => ({label: x, pick: () => this.setState({junkGone: s.junkGone.filter((y) => y !== x)})})), junkSomeGone: s.junkGone.length > 0,
      junkNew: () => this.setState({junkIs: "", junkText: "", junkWrong: ""}), junkOpen: s.junkIs !== null, junkIs: s.junkIs || "", junkWord: s.junkIs ? "Edit text" : "New text", junkDone: s.junkIs ? "Change it" : "Add it", junkText: s.junkText, junkWrong: s.junkWrong || "",
      setJunk: (e) => this.setState({junkText: e.target.value, junkWrong: ""}), keyJunk: (e) => { if (e.key === "Enter") { e.preventDefault(); this.keepJunk(); } }, saveJunk: () => this.keepJunk(), shutJunk: () => this.setState({junkIs: null, junkWrong: ""}),
      dropJunk: () => this.setState({junk: s.junk.filter((x) => x !== s.junkIs), junkGone: d.junk.given.includes(s.junkIs) ? [...s.junkGone, s.junkIs] : s.junkGone, junkIs: null}),
      sum_rd: s.on ? "Connected" : "Not connected", open_rd: s.open === "rd", word_rd: word("rd", s.on ? "Change" : "Set up"), flip_rd: flip("rd"), on: s.on, off: !s.on, addr: s.addr, key: s.key, joining: !!s.joining, rdWrong: s.rdWrong,
      setAddr: (e) => this.setState({addr: e.target.value, rdWrong: ""}), setKey: (e) => this.setState({key: e.target.value, rdWrong: ""}),
      connect: async () => { this.setState({joining: true, rdWrong: ""}); const r = await ask("/readeck", {on: true, address: s.addr, token: s.key}); this.setState(r.ok ? {joining: false, on: true, open: "", key: ""} : {joining: false, rdWrong: r.problems.join(" ")}); },
      leave: async () => { const r = await ask("/readeck", {on: false}); if (r.ok) this.setState({on: false, open: ""}); },
      sum_pw: d.locked ? "Set in your stack" : s.guarded ? "On, as " + s.user : "None", open_pw: s.open === "pw", word_pw: word("pw", s.guarded ? "Change" : "Set up"), flip_pw: flip("pw"), canPass: !d.locked, passed: s.guarded && !d.locked, name: s.name, pass: s.pass, passing: !!s.passing, pwWrong: s.pwWrong, pwSaid: s.pwSaid && s.open !== "pw", old: s.old, setOld: (e) => this.setState({old: e.target.value, pwWrong: ""}), passLabel: s.guarded ? "New password" : "Password",
      setName: (e) => this.setState({name: e.target.value, pwWrong: ""}), setPass: (e) => this.setState({pass: e.target.value, pwWrong: ""}), passWord: s.guarded ? "Change login" : "Turn on",
      guard: () => this.guard(),
      unguard: async () => { const r = await ask("/password", {on: false, old: this.state.old}); this.setState(r.ok ? {guarded: false, user: "", name: "", pass: "", old: "", open: "", pwSaid: false} : {pwWrong: r.problems.join(" ")}); },
      sum_lib: !usable.length ? (found.length ? "The folder can’t be written to" : "Folder not connected") : s.copies ? "Copies each new issue to " + s.copies : "Off", open_lib: s.open === "lib", word_lib: word("lib", usable.length ? "Change" : "Set up"), flip_lib: flip("lib"), linked: usable.length > 0, loose: !found.length, closed: !usable.length && found.length > 0, shut: found.map((f) => f.path).join(", "), gone: !!where && !!where.gone,
      copies: [{path: ""}, ...usable].map((f) => ({label: f.path || "Off", on: pressed(s.copies === f.path), pick: () => this.setState({copies: f.path})})),
      ver: d.version.now + (s.said ? ". " + s.said : ""), canCheck: d.version.can, checking: !!s.checking, fresh: s.fresh,
      check: async () => { this.setState({checking: true, said: "Looking…"}); const r = await ask("/update"); this.setState({checking: false, said: r.said ?? r.problems[0], fresh: r.fresh}); },
      install: async () => { const r = await ask("/update/install"); if (r.ok) { this.wait(); this.setState({}); } else this.setState({said: r.problems[0]}); }
    };
  }
}
const page = new Settings(JSON.parse(document.getElementById("data").textContent));
page.start();
addEventListener("beforeunload", (e) => { if (!page.leaving && page.changed()) e.preventDefault(); });
