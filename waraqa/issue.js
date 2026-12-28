// One issue: its newest copy, or a past one.
class One extends Page {
  constructor(data) { super(data); this.state = {why: false, all: false, open: "", asking: false, paused: data.paused, kept: !!data.early && data.early.kept, busy: data.busy, said: data.said, every: false}; if (data.busy) this.watch(); }
  watch() {                                            // until it's printed
    const look = async () => { try { const r = await (await fetch(`/issue/${this.data.id}/state`, {cache: "no-store"})).json(); if (!r.busy) { location.reload(); return; } } catch (e) { /* it may be restarting */ } setTimeout(look, 3000); };
    setTimeout(look, 2000);
  }
  async act(what, body) {
    const r = await ask(`/issue/${this.data.id}/${what}`, body);
    if (!r.ok) this.setState({said: r.problems.join(" ")});
    return r.ok;
  }
  renderVals() {
    const s = this.state, d = this.data, n = d.stories.length, past = d.past, show = s.every ? past : past.slice(0, 10);
    const plural = (k, one, many) => k + " " + (k === 1 ? one : many), last = d.newest;
    return {
      name: d.name, often: d.often, next: s.paused ? "Paused" : "Next: " + d.next, title: d.title || (s.busy ? "The first one is being printed" : "Nothing printed yet"),
      about: d.number ? ["Issue " + d.number, n ? plural(n, "story", "stories") : "", d.minutes ? plural(d.minutes, "minute", "minutes") : ""].filter(Boolean).join(", ") : "",
      cover: d.cover, bare: !d.cover, blankDay: d.blank && d.blank.day, blankMonth: d.blank && d.blank.month, blankSize: d.blank && d.blank.size, epub: d.epub, newest: last, busy: s.busy, printWord: d.word, said: s.busy ? "Printing. This takes a minute or two." : s.said,
      print: async () => { this.setState({busy: true, said: ""}); if (await this.act("print")) this.watch(); else this.setState({busy: false}); },
      reasons: d.stories.some((x) => x.why), why: pressed(s.why), whyLabel: s.why ? "Hide reasons" : "Why these stories?", flipWhy: () => this.setState({why: !s.why}), left: s.why && d.left,
      early: !!d.early && !s.kept && !s.busy, kept: !!d.early && s.kept && !s.busy, whose: d.early ? d.early.whose : "", Whose: d.early ? d.early.whose[0].toUpperCase() + d.early.whose.slice(1) : "",
      flipKept: async () => { if (await this.act("keep", {on: !s.kept})) location.reload(); },
      some: n > 0, long: n > 4, allLabel: s.all ? "Show fewer" : "Show all " + n, flipAll: () => this.setState({all: !s.all}),
      stories: (s.all ? d.stories : d.stories.slice(0, 4)).map((x) => ({title: x.title, link: x.link || null, meta: s.why && x.why ? x.why : [x.section, x.source, x.minutes ? plural(x.minutes, "minute", "minutes") : ""].filter(Boolean).join(", ")})),
      ...Object.fromEntries(["past", "man"].flatMap((k) => [["open_" + k, s.open === k], ["word_" + k, s.open === k ? "Close" : "Open"], ["flip_" + k, () => this.setState({open: s.open === k ? "" : k, asking: false})]])),
      hasPast: past.length > 0, pastSum: plural(past.length, "issue", "issues"), pastCount: past.length, morePast: past.length > show.length, showPast: () => this.setState({every: true}), past: show.map((x) => ({day: x.day, n: x.n, link: x.link})),
      edit: `/issue/${d.id}/edit`, copy: `/add?from=${d.id}`, pauseLabel: s.paused ? "Resume" : "Pause", flipPause: async () => { if (await this.act("pause", {on: !s.paused})) this.setState({paused: !s.paused}); },
      calm: !s.asking, asking: s.asking, ask: () => this.setState({asking: true}), unask: () => this.setState({asking: false}),
      askDelete: "Delete " + d.name + (d.total ? " and " + (d.total === 1 ? "its one issue" : d.total === 2 ? "both of its issues" : "all " + d.total + " of its issues") : "") + "?", remove: async () => { if (await this.act("delete")) location.href = "/"; else this.setState({asking: false}); }
    };
  }
}
new One(JSON.parse(document.getElementById("data").textContent)).start();
