// What was left out of an issue: each source, and why the best of its other stories weren't printed.
class Left extends Page {
  constructor(data) { super(data); this.state = {open: ""}; }
  renderVals() {
    const d = this.data, s = this.state;
    return {
      name: d.name, back: d.back, when: d.when, from: d.from, briefs: d.briefs ? d.briefs + (d.briefs === 1 ? " headline" : " headlines") : "",
      sections: d.sections.map((g, i) => ({title: g.title, sources: g.sources.map((x, k) => {
        const key = i + "/" + k, open = s.open === key;
        return {name: x.name, sum: x.sum, any: x.stories.length > 0, open: pressed(open), word: open ? "Close" : "Open", flip: () => this.setState({open: open ? "" : key}), shown: open,
          stories: x.stories.map((t) => ({title: t.title, link: t.link || null, why: t.why})), rest: x.more > 0 ? x.more + (x.ranked ? " more scored lower" : " more") : ""};
      })})),
    };
  }
}
new Left(JSON.parse(document.getElementById("data").textContent)).start();
