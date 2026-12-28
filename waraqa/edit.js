// Add an issue, and Edit issue. The settings arrive as they are in the settings file; what's typed here is kept
// apart from them, and only what was changed is written back, so that nothing else in the file moves.
const WEEK = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
const SCREENS = {"Kobo Clara": [1072, 1448], "Kobo Libra": [1264, 1680], "Kobo Elipsa": [1404, 1872], "Supernote Nomad": [1404, 1872],
  "Supernote Manta": [1920, 2560], "reMarkable 2": [1404, 1872], "Boox Go 10.3": [1860, 2480]};
const PRINT = {auto: "Full articles", feed: "Feed only", never: "Headlines"};
const FAVOUR = {weight_editors: "Top of their site", weight_coverage: "Widely covered", weight_fresh: "Recent", weight_taste: "Your taste"};
const METHODS = {automatic: "Automatic", shortlist: "Shortlist", everything: "Everything"}, OTHER = "Other";
const WPM = 230, NO_LIMIT = 50;
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const num = (v) => { const n = Math.round(Number(v)); return Number.isFinite(n) && n > 0 ? n : 0; };
const day = (text) => new Date(text + "T00:00:00Z"), plus = (d, n) => new Date(d.getTime() + n * 864e5), iso = (d) => d.toISOString().slice(0, 10);
const monday = (d) => (d.getUTCDay() + 6) % 7;

class Issue extends Page {
  constructor(data) {
    super(data);
    this.langs = data.languages;                         // {en: {label, months, …}}
    this.code = (label) => Object.keys(this.langs).find((k) => this.langs[k].label === label);
    this.base = data.defaults;
    this.kinds = data.kinds;                             // {sport: "Sport", …}
    const from = data.templates ? data.templates[0] : null;
    this.was = data.raw || from.raw;
    this.state = {...this.load(this.was, data.raw ? null : from.names), from: data.raw ? "" : from.id, open: "", show: 1};
    this.loaded = this.keepable(this.state);
    this.names = {...this.state.names};                  // as they were
    // Topics and words of your own, for all your papers; what comes with Waraqa and was removed; and what's changed in them.
    const {saved_topics: T, saved_words: W} = data.yours;
    Object.assign(this.state, {mine: T.mine, gone: T.gone, edits: [], words: W.mine, goneKinds: W.gone, wordEdits: []});
  }

  async labels() {
    if (!this.data.readeck) return;
    const r = await ask("/readeck/labels");
    this.setState(r.ok ? {tags: r.labels, tagsWrong: ""} : {tags: [], tagsWrong: r.problems.join(" ")});
  }
  // Every label in your order; new ones after it, before Other when that's last.
  inOrder(s) {
    const have = [...s.order, ...s.tagsOut], fresh = (s.tags || []).filter((x) => !have.includes(x)), list = s.order.filter((x) => !s.tagsOut.includes(x));
    if (!have.includes(OTHER)) return [...list, ...fresh, OTHER];
    const at = list[list.length - 1] === OTHER ? list.length - 1 : list.length;
    return [...list.slice(0, at), ...fresh, ...list.slice(at)];
  }

  // ── from the settings file to the page ──
  load(raw, names) {
    const p = {...this.base, ...raw.paper}, L = (c) => (this.langs[c] || {}).label;
    const two = !!p.second_language && !!this.langs[p.second_language], main = L(p.language) || "English", second = two ? L(p.second_language) : "None";
    const own = {}; Object.values(this.langs).forEach((x) => { own[x.label] = ""; });
    if (names) Object.keys(names).forEach((c) => { own[L(c)] = names[c]; });
    else { own[main] = p.name; if (two) own[second] = p.alt_name; }
    const size = p.screen.split(/\D+/).map(Number).sort((a, b) => a - b),   // always upright, as it prints
       key = Object.keys(SCREENS).find((k) => k === p.screen_name && same(SCREENS[k], size)) || Object.keys(SCREENS).find((k) => k === "Supernote Nomad" && same(SCREENS[k], size)) || Object.keys(SCREENS).find((k) => same(SCREENS[k], size));
    const first = p.every === "days" ? this.next({mode: "every", n: p.every_days, first: p.first_day}) : null;
    return {
      main, second, names: own, inside: p.headings === "cover" ? "Cover’s language" : p.headings ? L(p.headings) : main, lang1st: !p.lead_lang ? 0 : p.lead_lang === p.language ? 1 : 2,
      mode: p.every === "days" ? "every" : p.every, wd: p.weekdays.map((d) => WEEK.findIndex((w) => w.toLowerCase() === d)).sort((a, b) => a - b), date: String(p.month_day),
      n: p.every_days, first: p.first_day || (names ? "" : "2026-01-01"),       // (where the engine counts from, when nothing is set)
      start: first ? monday(first) : 0, time: p.ready_by.padStart(5, "0"), keep: p.keep_editions || "",
      sections: raw.section.map((x) => this.loadSection(x, p)), fill: p.selection === "shares" ? "section" : "source",
      fav: Object.keys(FAVOUR).filter((k) => p[k] > 0), feeds: raw.signal || [], allow: !p.skip_printed,
      skips: [...new Set([...p.leave_out.map((x) => this.kinds[x] || x), ...this.oldSkips(p.skip_titles)])],
      way: p.method, lead: p.shortlist_days, topics: p.topics, made: p.sections_from, cap: p.article_limit || "",
      read: {unread: p.readeck_unread, saved: p.readeck_saved, days: p.readeck_days, first: p.readeck_first}, order: p.labels, tagsOut: p.labels_out,
      mins: p.reading_minutes, text: p.justify ? "Justified" : "Normal", screen: key || "Custom", size,
      v: {longest: p.max_article_minutes || "", shortest: p.min_article_words ? Math.max(1, Math.round(p.min_article_words / WPM)) : "", briefs: p.max_briefs || "", each: p.briefs_per_source || ""}
    };
  }
  // Older files list words; the usual ones are shown as the kinds they stand for.
  oldSkips(words) {
    const left = new Set(words), out = [];
    Object.entries(this.data.kindWords).forEach(([k, list]) => { if (list.length && list.every((w) => left.has(w))) { out.push(this.kinds[k]); list.forEach((w) => left.delete(w)); } });
    return [...out, ...[...left].map((w) => w.trim())];
  }
  loadSection(x, p) {
    const main = p.language, other = p.second_language || Object.keys(this.langs).find((k) => k !== main);   // kept, in case it's added back
    return {raw: x, title: x["name_" + main] || x.name, ar: other ? x["name_" + other] || "" : "", max: x.max || "", share: x.share || "", sources: (x.source || []).map((s) => this.loadSource(s))};
  }
  loadSource(x) {
    const out = (x.leave_out || []).map((k) => this.kinds[k] || k), parts = new Set(x.skip || []);
    Object.entries(this.data.kindLinks).forEach(([k, list]) => { const hit = list.filter((w) => parts.has(w)); if (hit.length) { if (!out.includes(this.kinds[k])) out.push(this.kinds[k]); hit.forEach((w) => parts.delete(w)); } });
    if (x.kind === "readeck") { const s = {name: x.name, url: "", readeck: true, tags: x.labels || [], unread: x.unread ?? true, saved: x.saved || "last", days: x.saved_days || 30, max: (x.max ?? 2) >= NO_LIMIT ? "" : x.max ?? 2}; return {...s, raw: x, was: s}; }
    const s = {name: x.name, url: x.url, print: PRINT[x.fulltext || "auto"], out: [...out, ...parts], max: (x.max ?? 2) >= NO_LIMIT ? "" : x.max ?? 2,
      briefs: x.briefs === undefined || x.briefs < 0 ? "" : x.briefs, age: x.max_age_hours ? Math.round(x.max_age_hours / 2.4) / 10 : "", only: x.only || "", as: x.introduce_as || ""};
    return {...s, raw: x, was: s};
  }

  // ── and back ──
  save() {
    const s = this.state, w = this.loaded, raw = this.was, p = {...raw.paper}, C = (label) => this.code(label) || "";
    const put = (keys, values) => { if (keys.some((k) => !same(s[k], w[k]))) Object.assign(p, values()); };
    const two = s.second !== "None";
    Object.assign(p, {name: s.names[s.main].trim()});
    if (two || p.alt_name) p.alt_name = two ? s.names[s.second].trim() : "";
    p.language = C(s.main); p.second_language = two ? C(s.second) : "";
    put(["inside", "main", "second"], () => ({headings: !two || s.inside === s.main || !s.inside ? "" : s.inside === "Cover’s language" ? "cover" : C(s.inside)}));
    put(["lang1st", "main", "second"], () => ({lead_lang: !two || !s.lang1st ? "" : C(s.lang1st === 1 ? s.main : s.second)}));
    put(["mode", "wd", "date", "n", "first"], () => ({every: s.mode === "every" ? "days" : s.mode, ...(s.mode === "week" ? {weekdays: s.wd.map((i) => WEEK[i].toLowerCase())} : {}),
      ...(s.mode === "month" ? {month_day: Number(s.date)} : {}), ...(s.mode === "every" ? {every_days: Math.min(365, Math.max(2, num(s.n) || 3)), first_day: iso(this.next(s))} : {})}));
    if (this.data.templates && s.mode === "every") p.first_day = iso(this.next(s));
    put(["time"], () => ({ready_by: s.time})); put(["keep"], () => ({keep_editions: num(s.keep)}));
    put(["fill"], () => ({selection: s.fill === "section" ? "shares" : "classic"}));
    put(["fav"], () => Object.fromEntries(Object.keys(FAVOUR).map((k) => [k, s.fav.includes(k) ? (raw.paper[k] ?? this.base[k]) || this.base[k] || 30 : 0])));
    put(["way"], () => ({method: s.way})); put(["lead"], () => ({shortlist_days: Math.min(60, num(s.lead) || 7)})); put(["topics"], () => ({topics: s.topics}));
    put(["made"], () => ({sections_from: s.made})); put(["cap"], () => ({article_limit: Math.min(500, num(s.cap))}));
    put(["read"], () => ({readeck_unread: s.read.unread, readeck_saved: s.read.saved, readeck_days: Math.min(3650, num(s.read.days) || 30), readeck_first: s.read.first}));
    put(["order"], () => ({labels: s.order})); put(["tagsOut"], () => ({labels_out: s.tagsOut}));
    put(["skips"], () => ({leave_out: s.skips.map((x) => Object.keys(this.kinds).find((k) => this.kinds[k] === x) || x), skip_titles: []}));
    put(["allow"], () => ({skip_printed: !s.allow})); put(["mins"], () => ({reading_minutes: s.mins})); put(["text"], () => ({justify: s.text === "Justified"}));
    put(["screen", "size"], () => ({screen: this.size(s).join("x"), screen_name: s.screen === "Custom" ? "" : s.screen}));
    if (!same(s.v.longest, w.v.longest)) p.max_article_minutes = num(s.v.longest);
    if (!same(s.v.shortest, w.v.shortest)) p.min_article_words = num(s.v.shortest) * WPM;
    if (!same(s.v.briefs, w.v.briefs)) p.max_briefs = num(s.v.briefs);
    if (!same(s.v.each, w.v.each)) p.briefs_per_source = num(s.v.each) || 30;
    return {...raw, paper: p, section: s.sections.map((x) => this.saveSection(x, s)), signal: s.feeds};
  }
  saveSection(x, s) {
    const out = {...x.raw}, main = this.code(s.main), other = this.code(s.second);
    const title = x.title.trim();
    if (out["name_" + main] !== undefined) out["name_" + main] = title;
    if (!out["name_" + main] || !out.name) out.name = title;
    if (other && (x.ar.trim() || out["name_" + other] !== undefined)) out["name_" + other] = x.ar.trim();
    if (num(x.max) !== (out.max || 0)) out.max = num(x.max);
    if (String(x.share) !== String(out.share || "")) out.share = Math.min(100, num(x.share));
    out.source = x.sources.map((o) => this.saveSource(o));
    return out;
  }
  saveSource(o) {
    const out = {...o.raw}, ch = (k) => !same(o[k], o.was[k]);
    if (o.readeck) {
      if (ch("tags")) out.labels = o.tags;
      if (ch("unread")) out.unread = o.unread;
      if (ch("saved")) out.saved = o.saved;
      if (ch("days")) out.saved_days = Math.min(3650, num(o.days) || 30);
      if (ch("max")) out.max = num(o.max) || NO_LIMIT;
      return out;
    }
    out.name = o.name.trim(); out.url = /^\w+:\/\//.test(o.url.trim()) || !o.url.trim() ? o.url.trim() : "https://" + o.url.trim();
    if (ch("print")) out.fulltext = Object.keys(PRINT).find((k) => PRINT[k] === o.print);
    if (ch("max")) out.max = num(o.max) || (String(o.max).trim() === "0" ? 0 : NO_LIMIT);
    if (ch("briefs")) { out.briefs = String(o.briefs).trim() === "" ? -1 : num(o.briefs); delete out.in_brief; }
    if (ch("age")) out.max_age_hours = Math.round(Math.max(0, Number(o.age) || 0) * 24);
    if (ch("as")) out.introduce_as = o.as.trim();
    if (ch("only")) out.only = o.only.trim();
    if (ch("out")) { out.leave_out = o.out.map((x) => Object.keys(this.kinds).find((k) => this.kinds[k] === x) || x); out.skip = []; }
    return out;
  }
  // What a template sets, and what counts as a change.
  keepable(s) {
    const keys = ["main", "second", "names", "inside", "lang1st", "mode", "wd", "date", "n", "first", "time", "keep", "sections", "fill", "fav", "feeds", "allow", "skips", "mins", "text", "screen", "size", "v",
      "way", "lead", "topics", "made", "cap", "read", "order", "tagsOut"];
    return JSON.parse(JSON.stringify(Object.fromEntries(keys.map((k) => [k, s[k]]))));
  }
  changed(but = []) { if (!but.length && (this.state.edits.length || this.state.wordEdits.length)) return true; const now = this.keepable(this.state); return Object.keys(now).some((k) => !but.includes(k) && !same(now[k], this.loaded[k])); }
  size(s) { return SCREENS[s.screen] || s.size.map(num); }
  // What's wrong with a size that was typed, in words that say what to do. (The limits are config.parse_screen's.)
  sizeWrong(s) {
    const [w, h] = this.size(s), low = Math.ceil(w * 1.15), high = Math.floor(w * 2.4);
    if (s.screen !== "Custom") return "";
    return !w || !h ? "Give the screen’s width and height in pixels." : w < 480 ? "The screen’s width should be at least 480 pixels." : w > 2600 ? "The screen’s width can be up to 2600 pixels." :
      h < low ? `Covers are upright, so a screen ${w} wide should be at least ${low} high.` : h > Math.min(high, 3600) ? `A screen ${w} wide can be up to ${Math.min(high, 3600)} high.` : "";
  }

  // Words typed in one of the "Add word" boxes, and what to remember of the new ones.
  typed(text, have) {
    const s = this.state, kind = (x) => Object.values(this.kinds).find((k) => k.toLowerCase() === x.toLowerCase()), known = (x) => s.words.find((w) => w.is.toLowerCase() === x.toLowerCase());
    const all = [...new Set((text || "").split(",").map((x) => x.trim()).filter(Boolean).map((x) => kind(x) || (known(x) || {is: x}).is))], fresh = all.filter((x) => !kind(x) && !known(x));
    return {words: all.filter((x) => !have.includes(x)), keep: {words: [...s.words, ...fresh.map((x) => ({is: x, used: []}))], wordEdits: [...s.wordEdits, ...fresh.map((x) => ({was: "", now: x}))]}};
  }

  // The day of the next issue.
  next(s) {
    const today = day(this.data.today), late = this.data.now >= (s.time || "00:00"), from = late ? plus(today, 1) : today;
    if (s.mode === "every") {
      const n = Math.max(2, num(s.n) || 3);
      let d = s.first ? day(s.first) : plus(today, n);          // a new issue prints when it's added, then every n days
      while (d < from) d = plus(d, n);
      return d;
    }
    for (let i = 0; i < 70; i++) {
      const d = plus(from, i);
      if (s.mode === "day" || (s.mode === "week" ? s.wd.includes(monday(d)) : d.getUTCDate() === Number(s.date) || (plus(d, 1).getUTCDate() === 1 && Number(s.date) > d.getUTCDate()))) return d;
    }
    return from;
  }

  async send() {
    const s = this.state, empty = s.made === "own" && !s.sections.some((x) => x.sources.length);
    if (empty) { this.setState({asked: true, open: "sou", sec: null, src: null, find: false}); return; }
    if (this.sizeWrong(s)) { this.setState({open: "rea", sizeLeft: true, problems: [this.sizeWrong(s)]}); return; }
    this.setState({saving: true, problems: null});
    const zone = Intl.DateTimeFormat().resolvedOptions().timeZone;
    const r = await ask(this.data.save, {settings: this.save(), zone, yours: {saved_topics: s.edits, saved_words: s.wordEdits}});
    if (r.ok) { this.leaving = true; location.href = r.go || this.data.back; return; }
    this.setState({saving: false, problems: r.problems});
  }

  sourceView(s) {
    const all = s.sections, c = s.sec === null || s.sec === undefined ? null : all[s.sec], o = c && s.src !== null && s.src !== undefined ? c.sources[s.src] : null;
    const put = (sections, more) => this.setState({sections, ...more});
    const sec = (patch) => put(all.map((x, i) => (i === s.sec ? {...x, ...patch} : x)));
    const src = (patch) => sec({sources: c.sources.map((x, i) => (i === s.src ? {...x, ...patch} : x))});
    const type = (fn, k) => (e) => fn({[k]: e.target.value});
    const opt = (label, yes, pick) => ({label, on: pressed(yes), pick});
    const limit = (x) => (String(x.max).trim() === "" ? "Full articles" : "Up to " + x.max + (Number(x.max) === 1 ? " article" : " articles"));
    // What the site wouldn't give when the last issue printed, unless the source has been changed since.
    const refused = (x) => { const r = this.data.refused[x.name]; return !x.readeck && r && r.url === x.url && r.as === x.as.trim() ? r.what : ""; };
    const about = (x) => (x.readeck ? (x.unread ? "Unread articles" : "All articles") + (x.tags.length ? ", labelled " + x.tags.join(", ") : "") + (num(x.max) ? ", up to " + num(x.max) : "") : x.print === "Headlines" ? "Headlines" : refused(x) ? "Refused, so only headlines" : limit(x));
    const hit = s.hit, taken = all.flatMap((x) => x.sources.map((y) => y.name));
    const bring = (x) => put(all.map((y, i) => (i === s.sec ? {...y, sources: [...y.sources, this.loadSource(x)]} : y)), {find: false, src: null, addr: "", hit: null, newName: undefined, fresh: x.name, asked: false});
    const live = this.inOrder(s), sorted = (order) => this.setState({order, tagsOut: s.tagsOut}), read = (patch) => this.setState({read: {...s.read, ...patch}});
    const move = (i, by) => { const k = i + by; if (k < 0 || k >= live.length) return; const list = [...live]; [list[i], list[k]] = [list[k], list[i]]; sorted(list); };
    const helpRead = (x) => (x ? "What you haven’t finished or archived." : "Everything you saved, read or not.");
    const sumSaved = (x) => (x.unread ? "Unread, " : "All, ") + (x.saved === "last" ? "since the last issue" : x.saved === "days" ? "in the last " + (x.days || "…") + " days" : "from any time");
    const within = (p, x, set) => ({[p + "Saves"]: [["last", "Since the last issue"], ["days", "Recently"], ["any", "Any time"]].map(([k, label]) => opt(label, x.saved === k, () => set({saved: k}))),
      [p + "Recent"]: x.saved === "days", [p + "Days"]: x.days || "", [p + "SetDays"]: (e) => set({days: e.target.value}), [p + "DaysUnit"]: Number(x.days) === 1 ? "day" : "days"});
    const unreadAll = (x, set) => [["Unread", true], ["All", false]].map(([label, v]) => opt(label, !!x.unread === v, () => set({unread: v})));
    const fromReadeck = () => { let name = "Readeck", n = 2; while (taken.includes(name)) name = "Readeck " + n++; bring({name, kind: "readeck", max: 5, labels: (s.tags || []).filter((x) => x.toLowerCase() === c.title.trim().toLowerCase())}); };
    const topics = Object.keys(this.data.suggestions), about_ = s.subject || topics.find((x) => c && x.toLowerCase() === (c.raw.name || c.title).trim().toLowerCase()) || topics[0];
    const speaks = (x) => !x.lang || [this.code(s.main), this.code(s.second)].includes(x.lang);
    const longAgo = s.mode === "day" ? {} : {max_age_hours: 0, max: s.mode === "month" ? 6 : 4};             // an issue that isn't daily looks back to its last one
    const ideas = (yes) => (this.data.suggestions[about_] || []).filter((x) => (x.fulltext === "never") !== yes && speaks(x) && !taken.includes(x.name)).map((x) => ({name: x.name, pick: () => bring({...x, ...longAgo})}));
    // Examples, for sections as the template named them, in the languages it prints.
    const every = Object.values(this.data.suggestions).flat(), examples = all.map((x) => (this.data.examples[x.raw.name] || []).map((n) => every.find((y) => y.name === n)).filter((y) => y && speaks(y)));
    const find = async () => {
      const address = (s.addr || "").trim(); if (!address) return;
      this.setState({hit: "busy", newName: undefined});
      const r = await ask("/find", {address, as: s.as || ""});
      this.setState((n) => (n.hit === "busy" ? {hit: r.ok ? r : {why: r.error || r.problems[0], tip: "", refused: r.refused}} : {}));
    };
    const addFound = () => {
      let name = ((s.newName ?? hit.name) || hit.url).trim().slice(0, 60); if (taken.includes(name)) { this.setState({hit: {why: "You already have " + name + ".", tip: "You can change it from its section."}}); return; }
      bring({...longAgo, name, url: hit.url, ...(hit.lang ? {lang: hit.lang} : {}), ...(hit.front ? {featured_url: hit.front} : {}), ...(hit.ordered ? {ordered: true} : {}), ...(hit.headlines ? {fulltext: "never"} : (s.as || "").trim() ? {introduce_as: s.as.trim()} : {})});
    };
    const shift = (i, by) => { const k = i + by; if (k < 0 || k >= all.length) return; const list = [...all]; [list[i], list[k]] = [list[k], list[i]]; put(list); };
    const saveWord = () => { const t = this.typed(s.word, o.out); if (t.words.length) src({out: [...o.out, ...t.words]}); this.setState({...t.keep, word: "", wording: false}); };
    const even = Math.round(100 / Math.max(1, all.length)), full = s.made === "readeck" || all.some((x) => x.sources.length), kinds = Object.values(this.kinds);
    return {
      vList: !c, inside: !!c, vSec: !!c && !o, resting: !!c && !o && !s.find, vAdd: !!c && !o && !!s.find, vSrc: !!o, c: c || {}, o: o || {},
      sections: all.map((x, i) => ({title: x.title, who: x.sources.map((y) => y.name).join(", ") || "No sources yet", top: pressed(i === 0), end: pressed(i === all.length - 1), up: () => shift(i, -1), down: () => shift(i, 1), share: x.share === "" ? even : x.share,
        setShare: (e) => put(all.map((y, n) => ({...y, share: n === i ? e.target.value : y.share === "" ? even : y.share}))), edit: () => this.setState({sec: i, src: null, find: false})})),
      bare: examples.some((x) => x.length) && !all.some((x) => x.sources.length) && !s.sorting,
      fillAll: () => put(all.map((x, i) => ({...x, sources: examples[i].map((y) => this.loadSource({...y, ...longAgo}))})), {asked: false}),
      addSection: () => { let t = "New section", n = 2; while (all.some((x) => x.title === t)) t = "New section " + n++; put([...all, {raw: {}, title: t, ar: "", max: "", share: "", sources: []}], {sec: all.length, src: null, find: false}); },
      toList: () => this.setState({fresh: "", sec: null, src: null, find: false, wording: false, subject: ""}), toSection: () => this.setState({src: null, find: false, wording: false, subject: ""}),
      setTitle: type(sec, "title"), setAr: type(sec, "ar"), setMax: type(sec, "max"),
      dropSection: () => put(all.filter((_, i) => i !== s.sec), {sec: null, src: null, find: false}),
      vOwn: !c && s.made === "own", vRead: !c && s.made === "readeck", canLabel: this.data.readeck || s.made === "readeck", lab_wait: s.made === "readeck" && (s.tagsWrong || (this.data.readeck ? s.tags ? "" : "Reading your labels…" : "Readeck isn’t connected. Connect it in Settings.")),
      makers: [["own", "Your own"], ["readeck", "Readeck labels"]].map(([k, label]) => opt(label, s.made === k, () => this.setState({made: k, sorting: false, asked: false}))),
      labelled: live.map((x, i) => ({title: x, who: x === OTHER ? "No label" : "", top: pressed(i === 0), end: pressed(i === live.length - 1), up: () => move(i, -1), down: () => move(i, 1),
        drop: () => this.setState({order: live.filter((y) => y !== x), tagsOut: [...s.tagsOut, x]})})),
      gone: s.tagsOut.length > 0, tagsOut: s.tagsOut.map((x) => ({label: x, pick: () => this.setState({order: [...live, x], tagsOut: s.tagsOut.filter((y) => y !== x)})})),
      canSwap: live.length > 1, canDrop: live.length > 1 && !s.sorting, ...within("i", s.read, read), unreadAll: unreadAll(s.read, read), unreadHelp: helpRead(s.read.unread),
      iSum: sumSaved(s.read) + (s.read.first === "oldest" ? ", oldest first" : ""), firsts: [["Newest", "newest"], ["Oldest", "oldest"]].map(([label, v]) => opt(label, s.read.first === v, () => read({first: v}))),
      isFeed: !!o && !o.readeck, isReadeck: !!o && !!o.readeck, ...within("r", o && o.readeck ? o : {}, src), unread: o && o.readeck ? unreadAll(o, src) : [], srcHelp: o ? helpRead(o.unread) : "", rSum: o && o.readeck ? sumSaved(o) : "",
      anyLabel: !!o && !!o.readeck && !o.tags.length, tags: o && o.readeck ? o.tags.map((x) => ({label: x, pick: () => src({tags: o.tags.filter((y) => y !== x)})})) : [],
      moreTags: o && o.readeck ? (s.tags || []).filter((x) => !o.tags.includes(x)).map((x) => ({label: x, pick: () => src({tags: [...o.tags, x]})})) : [],
      someOwn: this.data.readeck && !!c && !c.sources.some((x) => x.readeck), ideasOwn: [{name: "Readeck", pick: fromReadeck}],
      canSort: !c && all.length > 1, sorting: !!s.sorting && (s.made === "readeck" || all.length > 1), steady: !s.sorting || all.length < 2, sortWord: s.sorting ? "Done reordering" : "Reorder", flipSort: () => this.setState({sorting: !s.sorting}),
      lacking: !!s.asked && !full, lackWhy: all.length ? "Add a source to one of your sections first, so there’s something to print." : "Add a section and a source first, so there’s something to print.",
      sources: c ? c.sources.map((x, i) => ({name: x.name, meta: (x.name === s.fresh ? "Added. " : "") + about(x), edit: () => this.setState({src: i, find: false, fresh: ""})})) : [],
      find: () => this.setState({find: true, as: "", addr: "", hit: null, newName: undefined, fresh: ""}),
      addr: s.addr || "", setAddr: (e) => this.setState({addr: e.target.value, hit: null, as: ""}), look: find, keyAddr: (e) => { if (e.key === "Enter") { e.preventDefault(); find(); } },
      busy: hit === "busy", shut: !!hit && (!!hit.refused || (hit === "busy" && !!s.as)), as_: s.as || "", setAs: (e) => this.setState({as: e.target.value}), missed: !!hit && !!hit.why, missWhy: hit ? hit.why : "", missTip: hit ? hit.tip : "", found: !!hit && !!hit.url,
      foundSum: hit && hit.url ? hit.count + (hit.count === 1 ? " story" : " stories") + " found. " + (hit.articles ? "This site refuses its articles, so only headlines are printed." : hit.headlines ? "This site refuses Waraqa, but its headlines come through Google News." : hit.full_text ? "The feed has full articles." : "Full articles are fetched from the site.") : "",
      titles: hit && hit.titles ? hit.titles.slice(0, 3).map((x) => ({t: x})) : [],
      newName: s.newName ?? (hit && hit.name ? hit.name : ""), setNewName: (e) => this.setState({newName: e.target.value}), addFound,
      offering: !(s.addr || "").trim(), ideasFull: ideas(true), ideasHead: ideas(false), someFull: ideas(true).length > 0, someHead: ideas(false).length > 0,
      subjects: topics.map((x) => opt(x, x === about_, () => this.setState({subject: x}))),
      full: !!o && o.print !== "Headlines", prints: o ? Object.values(PRINT).map((x) => opt(x, o.print === x, () => src({print: x}))) : [],
      printHelp: o ? {"Full articles": "Fetched from the site if the feed only has a summary.", "Feed only": "Full only when the publisher puts it all in the feed.", Headlines: "They go to In Brief."}[o.print] : "",
      denied: !!o && !!refused(o), deniedWhy: o ? {feed: "When the last issue printed, this site refused its feed. Its headlines came through Google News.", articles: "When the last issue printed, this site refused its articles. They were printed as headlines."}[refused(o)] || "" : "",
      setSrcAs: type(src, "as"),
      noOut: !!o && !o.readeck && !o.out.length, outs: o && !o.readeck ? o.out.map((x) => ({label: x, pick: () => src({out: o.out.filter((y) => y !== x)})})) : [],
      kinds: o && !o.readeck ? [...kinds.slice(0, 4).filter((x) => !s.goneKinds.includes(Object.keys(this.kinds).find((k) => this.kinds[k] === x))), ...s.words.map((w) => w.is)].filter((x) => !o.out.includes(x)).map((x) => ({label: x, pick: () => src({out: [...o.out, x]})})) : [],
      wording: !!s.wording, addWord: () => this.setState({wording: !s.wording, word: ""}), word: s.word || "", setWord: (e) => this.setState({word: e.target.value}),
      saveWord, keyWord: (e) => { if (e.key === "Enter") { e.preventDefault(); saveWord(); } },
      homes: o ? all.map((x, i) => opt(x.title, i === s.sec, () => { if (i !== s.sec) put(all.map((y, n) => (n === s.sec ? {...y, sources: y.sources.filter((_, m) => m !== s.src)} : n === i ? {...y, sources: [...y.sources, o]} : y)), {sec: i, src: all[i].sources.length}); })) : [],
      outSum: o && !o.readeck ? (o.out.length ? "Leaves out " + o.out.map((x) => x.toLowerCase()).join(", ") : "Nothing left out") : "",
      setSrcMax: type(src, "max"), setBriefs: type(src, "briefs"), setAge: type(src, "age"), setOnly: type(src, "only"), setName: type(src, "name"), setUrl: type(src, "url"),
      dropSource: () => put(all.map((y, i) => (i === s.sec ? {...y, sources: c.sources.filter((_, n) => n !== s.src)} : y)), {src: null}),
      repeats: [opt("Skip", !s.allow, () => this.setState({allow: false})), opt("Print again", !!s.allow, () => this.setState({allow: true}))],
      repeatHelp: s.allow ? "A story from another of your papers can appear here too." : "A story from another of your papers won’t appear here."
    };
  }

  renderVals() {
    const s = this.state, on = pressed, d = this.data;
    const two = s.second !== "None", lang = two && s.show === 2 ? s.second : s.main, L = this.langs[this.code(lang)], rtl = L.rtl, shown = s.names[lang] || (lang === s.main ? "" : s.names[s.main]);
    const rename = (l) => (e) => this.setState({names: {...s.names, [l]: e.target.value}});
    const nth = (n) => n + (n % 10 === 1 && n !== 11 ? "st" : n % 10 === 2 && n !== 12 ? "nd" : n % 10 === 3 && n !== 13 ? "rd" : "th");
    const nx = this.next(s), date = nx.getUTCDate(), en = this.langs.en.months;
    const often = s.mode === "day" ? "Every day" : s.mode === "every" ? "Every " + (s.n || "…") + " days"
      : s.mode === "week" ? (s.wd.length === 7 ? "Every day" : s.wd.length === 1 ? WEEK[s.wd[0]] + "s" : s.wd.map((i) => WEEK[i].slice(0, 3)).join(", ")) : "The " + nth(Number(s.date)) + " of every month";
    const cell = (label, full, yes, state) => ({label, full, on: on(yes), pick: () => this.setState(state)});
    const choice = (label, yes, state) => ({label, on: on(yes), pick: () => this.setState(state)});
    const fine = !this.sizeWrong(s), size = this.size(s), onScreen = s.screen !== "Custom" ? s.screen : fine ? size[0] + " × " + size[1] : "custom screen";
    const saveSkip = () => { const t = this.typed(s.skipWord, s.skips); this.setState({...t.keep, skips: [...s.skips, ...t.words], skipWord: "", skipping: false}); };
    // A word that's edited or deleted changes everywhere: here, in this paper's sources, and when it's saved in your other papers.
    const kindKey = (l) => Object.keys(this.kinds).find((k) => this.kinds[k] === l), listed = (l) => !s.goneKinds.includes(kindKey(l));
    const shutWord = {wordWas: "", wordNow: "", wordWrong: ""}, oneWord = s.wordWas ? s.words.find((w) => w.is === s.wordWas) : null;
    const swap = (now) => { const put = (list) => list.map((x) => (x === oneWord.is ? now : x)).filter(Boolean);
      return {...shutWord, skips: put(s.skips), sections: s.sections.map((x) => ({...x, sources: x.sources.map((y) => (!y.readeck && y.out.includes(oneWord.is) ? {...y, out: put(y.out)} : y))})), wordEdits: [...s.wordEdits, {was: oneWord.is, now}]}; };
    const saveOne = () => { const now = (s.wordNow || "").trim(); if (!now) return; if (now === oneWord.is) { this.setState(shutWord); return; }
      if (s.words.some((w) => w !== oneWord && w.is.toLowerCase() === now.toLowerCase()) || Object.values(this.kinds).some((k) => k.toLowerCase() === now.toLowerCase())) { this.setState({wordWrong: "You already have " + now + "."}); return; }
      this.setState({...swap(now), words: s.words.map((w) => (w === oneWord ? {...w, is: now} : w))}); };
    // A kind that comes with Waraqa can only be taken off the list, and out of this paper.
    const dropOne = () => { if (oneWord) { this.setState({...swap(""), words: s.words.filter((w) => w !== oneWord)}); return; }
      const k = kindKey(s.wordWas); this.setState({...shutWord, skips: s.skips.filter((x) => x !== s.wordWas), goneKinds: [...s.goneKinds.filter((x) => x !== k), k], wordEdits: [...s.wordEdits, {was: k, now: ""}]}); };
    const openWord = (l) => ({label: l, on: on(s.wordWas === l), edit: () => this.setState({wordWas: l, wordNow: l, wordWrong: ""})});
    const alsoIn = (used) => (used.length ? "Also in " + (used.length > 1 ? used.slice(0, -1).join(", ") + " and " : "") + used[used.length - 1] + ". It changes there too." : "");
    const label = (t) => t.split(":")[0].trim(), low = (t) => label(t).toLowerCase();
    // Every topic there is to pick: yours, then the ones that come with Waraqa, but for those you removed or made your own.
    const given = d.yours.saved_topics.given, here = [...s.mine, ...given.filter((g) => !s.gone.includes(g.is) && !s.mine.some((m) => low(m.is) === low(g.is)))];
    const wordsOf = (t) => (t.includes(":") ? t.split(":").slice(1).join(":").trim() : d.topicWords[t] || "");
    const editing = s.ownWas ? here.find((m) => low(m.is) === s.ownWas.toLowerCase()) : null, came = (t) => (given.find((g) => low(g.is) === low(t)) || {}).is;
    const closed = {own: "", ownWords: "", ownWas: "", ownWrong: "", adding: false};
    // One that's edited changes wherever it's used. A suggested one that's edited becomes yours.
    const saveOwn = () => {
      const x = (s.own || "").replace(/:/g, " ").trim(), w = (s.ownWords || "").trim(), now = w ? x + ": " + w : x; if (!x) return;
      if (editing && x === label(editing.is) && w === wordsOf(editing.is)) { this.setState(closed); return; }
      if (here.some((m) => m !== editing && low(m.is) === x.toLowerCase())) { this.setState({ownWrong: "You already have " + x + "."}); return; }
      if (!w && came(x)) { if (editing) this.setState({ownWrong: "Give it some words to look for."}); else { bringBack(came(x)); this.setState((n) => ({...closed, topics: [...n.topics, came(x)]})); } return; }
      const was = editing ? label(editing.is) : "", left = editing && came(was) && x.toLowerCase() !== was.toLowerCase() ? [...s.gone, came(was)] : s.gone, one = {is: now, used: editing ? editing.used : []};
      this.setState({...closed, gone: left, mine: editing && s.mine.includes(editing) ? s.mine.map((m) => (m === editing ? one : m)) : [...s.mine, one],
        topics: editing ? s.topics.map((t) => (low(t) === was.toLowerCase() ? now : t)) : [...s.topics, now], edits: [...s.edits, {was, now}]});
    };
    const dropOwn = () => { const was = label(editing.is); this.setState({...closed, mine: s.mine.filter((m) => m !== editing), gone: came(was) ? [...s.gone.filter((x) => x !== came(was)), came(was)] : s.gone, topics: s.topics.filter((t) => low(t) !== was.toLowerCase()), edits: [...s.edits, {was, now: ""}]}); };
    const bringBack = (x) => this.setState((n) => ({gone: n.gone.filter((y) => y !== x), edits: [...n.edits, {was: "", now: x}]}));
    const openOwn = (t) => ({label: label(t), on: on(!!editing && low(editing.is) === low(t)), edit: () => { const m = here.find((x) => low(x.is) === low(t)) || {is: t}; this.setState({own: label(m.is), ownWords: wordsOf(m.is), ownWas: label(m.is), ownWrong: "", adding: true}); }});
    const favours = Object.entries(FAVOUR).filter(([k]) => k !== "weight_taste" || s.way === "shortlist").map(([k, label]) => ({label, on: on(s.fav.includes(k)), pick: () => { const next = s.fav.includes(k) ? s.fav.filter((x) => x !== k) : [...s.fav, k]; if (next.some((x) => x !== "weight_taste" || s.way === "shortlist")) this.setState({fav: next}); }}));
    const sums = {
      pub: often + " at " + s.time, sou: s.made === "readeck" ? "Readeck labels" + (num(s.cap) ? ", up to " + num(s.cap) + " articles" : ", no limit") : s.sections.map((x) => x.title).join(", ") || "None yet", sel: s.way === "shortlist" ? "Shortlist, " + (num(s.lead) || "…") + (num(s.lead) === 1 ? " day" : " days") + " before" : METHODS[s.way],
      rea: s.made === "readeck" ? onScreen : s.way !== "everything" ? s.mins + " minutes, " + onScreen : (num(s.cap) ? "Up to " + num(s.cap) + " articles, " : "No limit, ") + onScreen,
      lan: "\u2068" + (s.names[s.main] || "No name") + "\u2069, in " + (two ? s.main + " and " + s.second : s.main)};
    const rows = {};
    Object.keys(sums).forEach((k) => { const o = s.open === k; rows["sum_" + k] = sums[k]; rows["open_" + k] = o; rows["word_" + k] = o ? "Done" : "Change";
      rows["flip_" + k] = () => this.setState({open: o ? "" : k, sec: null, src: null, find: false, wording: false, picking: false, sorting: false, comparing: false}); });
    const vals = {};
    Object.keys(s.v).forEach((k) => { vals["v_" + k] = s.v[k]; vals["s_" + k] = (e) => this.setState({v: {...s.v, [k]: e.target.value}}); });
    const start = (t) => {
      const now = this.keepable(s), before = this.changed(["names", "main", "second"]) ? {...now, from: s.from, was: this.was, loaded: this.loaded} : s.before;
      const fresh = this.load(t.raw, t.names), old = d.templates.find((x) => x.id === s.from).names;
      // A name typed here stays; one that came with the template before is replaced by this one's.
      Object.keys(this.langs).forEach((c) => { const l = this.langs[c].label; if (s.names[l] !== (old[c] || "")) fresh.names[l] = s.names[l]; });
      this.was = t.raw; this.loaded = this.keepable(this.load(t.raw, t.names));
      this.setState({...fresh, main: s.main, second: s.second, inside: s.inside, lang1st: s.lang1st, screen: s.screen, size: s.size, from: t.id, before, sec: null, src: null, find: false, wording: false, sorting: false, asked: false, problems: null});
    };
    const spareFeeds = d.compare.filter((x) => !s.feeds.some((y) => y.name === x.name || y.url === x.url) && (!x.lang || [this.code(s.main), this.code(s.second)].includes(x.lang)));
    const findFeed = async () => {
      const address = (s.feedAddr || "").trim(); if (!address) return;
      this.setState({feedHelp: "Looking…"});
      const r = await ask("/find", {address});
      if (!r.ok) { this.setState({feedHelp: r.error || r.problems[0]}); return; }
      this.setState((n) => ({feeds: [...n.feeds, {name: (r.name || address).slice(0, 60), url: r.url, ...(r.lang ? {lang: r.lang} : {})}], feedAddr: "", feedHelp: "", comparing: false}));
    };
    const art = s.from || {day: "daily", week: "weekly", month: "monthly", every: "saved"}[s.mode], lengths = [...new Set([15, 30, 45, 60, 90, 120, s.mins])].sort((a, b) => a - b);
    const inside = s.inside === "Cover’s language" || s.inside === s.second ? s.inside : s.main, drop = (x) => () => this.setState({main: x === s.main ? s.second : s.main, second: "None", show: 1, inside: "", lang1st: 0});
    return {...rows, ...vals, ...this.sourceView(s),
      heading: d.raw && !d.copying ? "Edit paper" : "Add a paper", back: d.back, cancel: () => { this.leaving = true; }, doneWord: d.raw && !d.copying ? "Save" : "Add", saving: !!s.saving, save: () => this.send(), adding_: !d.raw || d.copying,
      wrong: !!s.problems, problems: (s.problems || []).map((t) => ({t})), others: d.others,
      starters: d.copying ? [] : (d.templates || []).map((t) => ({label: t.label, on: on(t.id === s.from), pick: () => start(t)})),
      undoing: !!s.before && !this.changed(["names", "main", "second", "inside", "lang1st", "screen", "size"]), undo: () => { const {was, loaded, ...old} = s.before; this.was = was; this.loaded = loaded; this.setState({...old, before: null, sec: null, src: null}); },
      firstWord: d.raw && !d.copying ? "Next issue" : "First issue", first: this.nice(nx) + " at " + s.time,
      artW: art === "weekly", artM: art === "monthly", artS: art === "saved" || art === "blank",
      favours, covered: s.fav.includes("weight_coverage"), favSum: [...favours.filter((x) => x.on === "true").map((x, i) => (i ? x.label.toLowerCase() : x.label)), ...s.topics.map(label)].join(", "),
      taste: s.way === "shortlist" && s.fav.includes("weight_taste"), noTopics: !s.topics.length, topicHelp: s.topics.length > 0 && !s.revising, mine: s.topics.map((t) => ({...openOwn(t), pick: () => this.setState({topics: s.topics.filter((x) => x !== t)})})),
      moreTopics: here.map((m) => m.is).filter((x) => !s.topics.some((t) => low(t) === low(x))).map((x) => ({...openOwn(x), pick: () => this.setState({topics: [...s.topics, x]})})),
      adding: !!s.adding && !editing, addTopic: () => this.setState({...closed, revising: false, adding: !s.adding || !!editing}),
      revising: !!s.revising, calmTopics: !s.revising, reviseWord: s.revising ? "Done editing" : "Edit topics", flipRevise: () => this.setState({...closed, revising: !s.revising}), openTopic: !!editing, ownUsed: editing ? alsoIn(editing.used) : "", editedName: editing ? label(editing.is) : "",
      goneTopics: s.gone.map((x) => ({label: x, pick: () => bringBack(x)})), someGone: s.revising && s.gone.length > 0,
      dropOwn, ownWrong: s.ownWrong || "", closeOwn: () => this.setState(closed), own: s.own || "", setOwn: (e) => this.setState({own: e.target.value, ownWrong: ""}), ownWords: s.ownWords || "", setOwnWords: (e) => this.setState({ownWords: e.target.value}),
      saveOwn, keyOwn: (e) => { if (e.key === "Enter") { e.preventDefault(); saveOwn(); } },
      short: s.way === "shortlist", lead: s.lead, setLead: (e) => this.setState({lead: e.target.value}), fixLead: () => this.setState({lead: Math.min(60, num(s.lead) || 7)}), leadUnit: (num(s.lead) === 1 ? "day" : "days") + " before the issue",
      feeds: s.feeds.map((x) => ({name: x.name, drop: () => this.setState({feeds: s.feeds.filter((y) => y !== x)})})), comparing: !!s.comparing, flipCompare: () => this.setState({comparing: !s.comparing, feedAddr: "", feedHelp: ""}),
      spareFeeds: spareFeeds.map((x) => ({name: x.name, pick: () => this.setState({feeds: [...s.feeds, x]})})), feedAddr: s.feedAddr || "", setFeedAddr: (e) => this.setState({feedAddr: e.target.value, feedHelp: ""}),
      feedHelp: s.feedHelp || "Only its headlines are read, to see what’s widely covered.", findFeed, keyFeed: (e) => { if (e.key === "Enter") { e.preventDefault(); findFeed(); } },
      minutes: s.made === "own" && s.way !== "everything", capHere: s.made === "own" && s.way === "everything", timed: s.way !== "everything", picks: s.made === "own", bySection: s.fill === "section", v_cap: s.cap, s_cap: (e) => this.setState({cap: e.target.value}),
      shareSum: s.fill === "section" ? "Stories set for each section" : "Stories equal from each source", fillHelp: s.fill === "section" ? "Choose how much of the issue each one gets." : "Sections with more sources get more stories.",
      fills: [["source", "Equal from each source"], ["section", "Set for each section"]].map(([v, label]) => choice(label, s.fill === v, {fill: v})),
      ways: Object.entries(METHODS).map(([v, l]) => choice(l, s.way === v, {way: v, ...(v === "shortlist" && s.way !== v && !s.fav.includes("weight_taste") ? {fav: [...s.fav, "weight_taste"]} : {})})),
      help: {automatic: "Waraqa picks the best.", shortlist: "You pick from the best, or it fills itself.", everything: num(s.cap) ? "Newest first, up to " + num(s.cap) + " articles." : "Every article, newest first."}[s.way],
      texts: ["Normal", "Justified"].map((x) => choice(x, s.text === x, {text: x})),
      lenSum: num(s.v.shortest) && num(s.v.longest) ? s.v.shortest + " to " + s.v.longest + " minutes each" : num(s.v.longest) ? "Up to " + s.v.longest + " minutes each" : num(s.v.shortest) ? s.v.shortest + (num(s.v.shortest) === 1 ? " minute" : " minutes") + " or more each" : "Any length",
      noSkips: !s.skips.length, skips: s.skips.map((label) => ({...openWord(label), pick: () => this.setState({skips: s.skips.filter((x) => x !== label)})})),
      rewording: !!s.rewording, calmWords: !s.rewording, rewordWord: s.rewording ? "Done editing" : "Edit words", flipReword: () => this.setState({...shutWord, skipping: false, rewording: !s.rewording}),
      openWord: !!oneWord, openKind: !!s.wordWas && !oneWord, wordUsed: oneWord ? alsoIn(oneWord.used) : "", editedWord: s.wordWas || "",
      goneWords: s.goneKinds.map((k) => ({label: this.kinds[k], pick: () => this.setState({goneKinds: s.goneKinds.filter((x) => x !== k), wordEdits: [...s.wordEdits, {was: "", now: k}]})})), someGoneWords: s.rewording && s.goneKinds.length > 0,
      wordNow: s.wordNow || "", setWordNow: (e) => this.setState({wordNow: e.target.value, wordWrong: ""}), wordWrong: s.wordWrong || "", keyOne: (e) => { if (e.key === "Enter") { e.preventDefault(); saveOne(); } }, saveOne, dropOne, shutOne: () => this.setState(shutWord),
      skipKinds: [...Object.values(this.kinds).filter(listed), ...s.words.map((w) => w.is)].filter((x) => !s.skips.includes(x)).map((label) => ({...openWord(label), pick: () => this.setState({skips: [...s.skips, label]})})),
      skipping: !!s.skipping, addSkip: () => this.setState({...shutWord, rewording: false, skipping: !s.skipping, skipWord: ""}), skipWord: s.skipWord || "", setSkipWord: (e) => this.setState({skipWord: e.target.value}),
      saveSkip, keySkip: (e) => { if (e.key === "Enter") { e.preventDefault(); saveSkip(); } },
      one: !two, two, main: s.main, second: s.second, tongues: (two ? [s.main, s.second] : [s.main]).map((x) => ({label: x, can: two, only: !two, pick: drop(x)})),
      spare: Object.values(this.langs).map((x) => x.label).filter((x) => x !== s.main && x !== s.second).map((x) => ({label: x, pick: () => { const pair = Object.values(this.langs).map((y) => y.label).filter((y) => y === x || y === s.main);
        this.setState({main: pair[0], second: pair[1], inside: s.main, show: s.main === pair[0] ? 1 : 2, names: {...s.names, [x]: s.names[x] || (s.from && d.templates.find((t) => t.id === s.from).names[this.code(x)]) || ""}}); }})),
      langSum: (inside === "Cover’s language" ? "Headings in the cover’s language" : "Headings in " + inside) + (s.lang1st ? ", " + (s.lang1st === 1 ? s.main : s.second) + " cover story" : ""),
      insides: [s.main, s.second, "Cover’s language"].map((x) => choice(x, inside === x, {inside: x})), leads: ["Strongest", "Prefer " + s.main, "Prefer " + s.second].map((x, i) => choice(x, (s.lang1st || 0) === i, {lang1st: i})),
      nameMost: d.nameMost, nameFull: [s.main, ...(two ? [s.second] : [])].some((l) => (s.names[l] || "").length >= d.nameMost && s.names[l] !== this.names[l]),
      name1: s.names[s.main], name2: two ? s.names[s.second] : "", setName1: rename(s.main), setName2: rename(s.second), shows: [s.main, s.second].map((label, i) => choice(label, (s.show === 2) === (i === 1), {show: i + 1})),
      screen: s.screen, picking: !!s.picking, screenWord: s.picking ? "Close" : "Change", flipScreen: () => this.setState({picking: !s.picking}), ownScreen: s.screen === "Custom" && !s.picking, pixels: s.screen === "Custom" ? "" : size[0] + " × " + size[1],
      screens: [...Object.keys(SCREENS), "Custom"].filter((x) => x !== s.screen).map((x) => ({label: x, size: SCREENS[x] ? SCREENS[x].join(" × ") : "Width and height", pick: () => this.setState({screen: x, size: SCREENS[x] || size, picking: false})})),
      sw: s.size[0], sh: s.size[1], setW: (e) => this.setState({size: [e.target.value, s.size[1]], problems: null}), setH: (e) => this.setState({size: [s.size[0], e.target.value], problems: null}), leaveSize: () => this.setState({sizeLeft: true}), sizeWrong: s.sizeLeft && !s.problems && this.sizeWrong(s), ratio: fine ? size[0] + " / " + size[1] : "3 / 4",
      shown, dir: rtl ? "rtl" : "ltr", issue: L.issue.replace("{}", String(d.number).replace(/\d/g, (n) => L.digits[n])), headline: L.headline, day: String(date).replace(/\d/g, (n) => L.digits[n]), month: rtl ? L.months[nx.getUTCMonth()] : L.months[nx.getUTCMonth()].toUpperCase(),
      textFont: rtl ? "'Scheherazade New', Crimson, serif" : "Crimson, serif", nameFont: rtl ? "'Aref Ruqaa', 'Scheherazade New', serif" : "Cardo, serif", nameWeight: rtl ? 400 : 700, nameSize: Math.min(rtl ? 24 : 16.4, (rtl ? 190 : 158) / Math.max(1, shown.length)) + "cqw",
      modes: [["day", "Daily"], ["week", "Weekly"], ["month", "Monthly"], ["every", "Every few days"]].map(([v, label]) => choice(label, v === s.mode, {mode: v, ...(v === "every" && !s.first && !d.templates ? {first: iso(this.next({...s, mode: "day"})), start: monday(this.next({...s, mode: "day"}))} : {})})),
      isEvery: s.mode === "every", isWeek: s.mode === "week", isMonth: s.mode === "month", n: s.n, setN: (e) => this.setState({n: e.target.value}), fixN: () => this.setState({n: Math.min(365, Math.max(2, num(s.n) || 3))}),
      starts: WEEK.map((full, i) => cell(full.slice(0, 3), full, monday(nx) === i, {first: iso(plus(this.next({...s, mode: "week", wd: [i]}), 0))})),
      time: s.time, setTime: (e) => { if (e.target.value) this.setState({time: e.target.value}); }, keep: s.keep, setKeep: (e) => this.setState({keep: e.target.value}), fixKeep: () => this.setState({keep: String(s.keep).trim() === "" ? "" : Math.min(999, num(s.keep)) || ""}),
      days: WEEK.map((full, i) => ({full, label: full.slice(0, 3), on: on(s.wd.includes(i)), pick: () => { const wd = s.wd.includes(i) ? s.wd.filter((x) => x !== i) : [...s.wd, i].sort((a, b) => a - b); if (wd.length) this.setState({wd}); }})),
      dates: [...Array(31)].map((_, i) => cell(String(i + 1), "The " + nth(i + 1), s.date === String(i + 1), {date: String(i + 1)})), isLate: Number(s.date) > 28,
      lengths: lengths.map((n) => choice(String(n), n === s.mins, {mins: n}))
    };
  }
  nice(d) { return WEEK[monday(d)] + " " + d.getUTCDate() + " " + this.langs.en.months[d.getUTCMonth()]; }
}
const page = new Issue(JSON.parse(document.getElementById("data").textContent));
page.start();
page.labels();
addEventListener("beforeunload", (e) => { if (!page.leaving && page.changed()) e.preventDefault(); });
