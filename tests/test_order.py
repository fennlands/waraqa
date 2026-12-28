"""The pages follow the contents page: the lead first, the rest of its section, then the others.
Run: python tests/test_order.py /tmp/order"""
import os
import re
import shutil
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, os.getcwd())
OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/order")
shutil.rmtree(OUT, ignore_errors=True)
OUT.mkdir(parents=True)
os.environ.update(WARAQA_CONFIG=str(OUT / "config.toml"), WARAQA_DATA=str(OUT / "data"))
shutil.copy("config.example.toml", OUT / "config.toml")
from waraqa import config, epub, plan

cfg = config.load()
one, two = cfg.sections[0].name, cfg.sections[1].name


def story(n, section):
    source = next(s for s in cfg.sources if s.section == section)
    return plan.Story(source=source, title=f"Headline {n}", link=f"https://example.com/{n}", published=None, lang="en",
                      body="<p>Some words to read.</p>", id=f"s{n}")


def orders(ed):
    """The headlines as listed on the contents page, in the reader's own menu, and page by page."""
    path = OUT / "paper.epub"
    epub.write(cfg, ed, path)
    with zipfile.ZipFile(path) as z:
        read = lambda f: z.read(f"OEBPS/{f}").decode()
        opf = read("content.opf")
        href = dict(re.findall(r'<item id="([^"]+)" href="([^"]+)"', opf))
        spine = [href[i] for i in re.findall(r'<itemref idref="([^"]+)"', opf)]
        pages = [re.search(r'class="headline">([^<]+)', read(f))[1] for f in spine if re.match(r"a\d", f)]
        found = lambda f: list(dict.fromkeys(re.findall(r"Headline \d", read(f))))
        return found("front.xhtml"), found("nav.xhtml"), pages


a, b, c, d = story(1, one), story(2, one), story(3, two), story(4, two)
for lead, want in ((b, "2134"), (a, "1234"), (d, "4312")):     # d: only the second section had a picture
    ed = plan.Edition(date=datetime.now(timezone.utc), number=1, lead=lead, articles=plan.lead_first([a, b, c, d], lead))
    want = [f"Headline {n}" for n in want]
    assert orders(ed) == (want, want, want), (want, orders(ed))
assert plan.lead_first([], None) == []
print("order: all checks passed")
