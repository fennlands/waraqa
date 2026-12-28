// The shortlist: tick what goes in the issue.
class Shortlist extends Page {
  constructor(data) {
    super(data);
    this.list = data.items;                                                    // best first
    this.first = this.list.map((x) => x.suggested);
    const saved = this.list.map((x) => x.picked);
    // The ticked ones first, then as many others as there's a point in seeing at once.
    this.begin = (on) => { const order = [...this.list.keys()].sort((a, b) => on[b] - on[a] || a - b);
      return {picked: on, order, opened: {}, shown: Object.fromEntries(data.sections.map((g) => [g, this.list.filter((x, i) => x.section === g && on[i]).length + 2]))}; };
    this.was = saved;
    this.state = this.begin(saved);
  }
  changed() { return this.state.picked.some((x, i) => x !== this.was[i]); }
  renderVals() {
    const s = this.state, d = this.data, rows = this.list.map((x, i) => ({...x, link: x.link || null, dir: x.lang === "ar" ? "rtl" : "ltr", on: s.picked[i], ink: s.picked[i] ? "#111" : "#5c5c58",
      meta: x.from + ", " + x.minutes + (x.minutes === 1 ? " minute" : " minutes") + (x.taste ? ", your taste" : ""), pick: () => this.setState({picked: s.picked.map((v, k) => (k === i ? !v : v))})}));
    const total = rows.reduce((n, r) => n + (r.on ? r.minutes : 0), 0), n = s.picked.filter(Boolean).length;
    const fold = (g) => { const f = this.begin(s.picked), other = (i) => this.list[i].section !== g;
      this.setState({order: [...s.order.filter(other), ...f.order.filter((i) => !other(i))], shown: {...s.shown, [g]: f.shown[g]}, opened: {...s.opened, [g]: false}}); };
    return {
      name: d.name, prints: d.prints, saving: !!s.saving, wrong: s.wrong, cancel: () => { this.leaving = true; },
      groups: d.sections.map((title) => {
        const all = s.order.map((i) => rows[i]).filter((r) => r.section === title), items = all.filter((r, i) => i < s.shown[title] || r.on), left = all.length - items.length;
        return {title, items, more: left > 0, left: left + " left", long: !!s.opened[title], grow: () => this.setState({shown: {...s.shown, [title]: s.shown[title] + 5}, opened: {...s.opened, [title]: true}}), cut: () => fold(title)};
      }),
      sum: n + " picked, " + total + " of " + d.minutes + " minutes", tone: total > d.minutes * 1.05 ? "#9c1c1c" : "#111",
      differs: s.picked.some((x, i) => x !== this.first[i]), reset: () => this.setState(this.begin(this.first)),
      save: async () => { this.setState({saving: true, wrong: ""}); const r = await ask(`/issue/${d.id}/shortlist`, {picked: this.list.filter((_, i) => s.picked[i]).map((x) => x.id)});
        if (r.ok) { this.leaving = true; location.href = "/"; } else this.setState({saving: false, wrong: r.problems.join(" ")}); }
    };
  }
}
const page = new Shortlist(JSON.parse(document.getElementById("data").textContent));
page.start();
addEventListener("beforeunload", (e) => { if (!page.leaving && page.changed()) e.preventDefault(); });
