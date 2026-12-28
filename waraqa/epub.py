"""Writes the issue as an EPUB. Its contents list is there in the older form too, for readers that need it."""
import uuid
import zipfile
from datetime import datetime, timezone
from html import escape
from zoneinfo import ZoneInfo

from . import cover, render
from .languages import LANGUAGES


def _x(s):
    return escape(s or "", quote=True)


def write(cfg, ed, path):
    files = {}         # name -> (bytes, media-type)
    spine = []
    toc = []           # (title, href, [children])
    cfg._headings = ed.lead.lang if ed.lead else ""
    words = LANGUAGES[cfg.headings_in].words

    file_of = {s.id: f"a{i:02d}.xhtml" for i, s in enumerate(ed.articles, 1)}

    files["style.css"] = (render.css(cfg).encode(), "text/css")
    for f in ["CrimsonText-Regular.ttf", "CrimsonText-Italic.ttf", "CrimsonText-Bold.ttf",
              "Amiri-Regular.ttf", "Amiri-Bold.ttf", "ScheherazadeNew-Regular.ttf", "ScheherazadeNew-Bold.ttf"]:
        files[f"fonts/{f}"] = ((cfg.assets_dir / "fonts" / f).read_bytes(), "font/ttf")

    files["images/cover.jpg"] = (cover.make(cfg, ed), "image/jpeg")
    for s in ed.articles:
        if s.image:
            files[f"images/{s.id}.jpg"] = (s.image, "image/jpeg")

    files["cover.xhtml"] = (render.cover_page(cfg).encode(), "application/xhtml+xml")
    spine.append("cover.xhtml")
    files["front.xhtml"] = (render.front(cfg, ed, file_of).encode(), "application/xhtml+xml")
    spine.append("front.xhtml")
    toc.append((words["contents"], "front.xhtml", []))

    pages = [s.section for s in ed.articles]
    for sec in sorted(cfg.sections, key=lambda c: pages.index(c.name) if c.name in pages else len(pages)):
        stories = [s for s in ed.articles if s.section == sec.name]
        if not stories:
            continue
        toc.append((sec.name, file_of[stories[0].id],
                    [(f"{s.title} — {s.outlet}", file_of[s.id], []) for s in stories]))
    for s in ed.articles:
        name = file_of[s.id]
        files[name] = (render.article(cfg, s).encode(), "application/xhtml+xml")
        spine.append(name)
    if ed.briefs:
        files["briefs.xhtml"] = (render.briefs(cfg, ed).encode(), "application/xhtml+xml")
        spine.append("briefs.xhtml")
        toc.append((words["brief"], "briefs.xhtml", []))

    local = ed.date.astimezone(ZoneInfo(cfg.timezone))
    day = local.strftime("%Y-%m-%d")
    title = f"{cfg.name} — {local.strftime('%-d %B %Y')}"

    # navigation documents
    def nav_ol(items):
        return "<ol>" + "".join(
            f'<li><a href="{h}">{_x(t)}</a>{nav_ol(c) if c else ""}</li>' for t, h, c in items) + "</ol>"
    nav = render.page(words["contents"], f'<nav epub:type="toc" id="toc"><h2>{words["contents"]}</h2>{nav_ol(toc)}</nav>')
    files["nav.xhtml"] = (nav.encode(), "application/xhtml+xml")

    n = [0]
    def ncx_points(items):
        out = ""
        for t, h, c in items:
            n[0] += 1
            out += (f'<navPoint id="p{n[0]}" playOrder="{n[0]}"><navLabel><text>{_x(t)}</text></navLabel>'
                    f'<content src="{h}"/>{ncx_points(c)}</navPoint>')
        return out
    uid = f"urn:uuid:{uuid.uuid5(uuid.NAMESPACE_URL, cfg.name + day)}"
    ncx = (f'<?xml version="1.0" encoding="utf-8"?>\n<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" '
           f'version="2005-1"><head><meta name="dtb:uid" content="{uid}"/></head>'
           f'<docTitle><text>{_x(title)}</text></docTitle><navMap>{ncx_points(toc)}</navMap></ncx>')
    files["toc.ncx"] = (ncx.encode(), "application/x-dtbncx+xml")

    ids = {}
    manifest = []
    for i, (name, (_, mt)) in enumerate(files.items()):
        ids[name] = "nav" if name == "nav.xhtml" else ("cover-img" if name == "images/cover.jpg" else f"f{i}")
        props = ' properties="nav"' if name == "nav.xhtml" else \
            (' properties="cover-image"' if name == "images/cover.jpg" else "")
        manifest.append(f'<item id="{ids[name]}" href="{name}" media-type="{mt}"{props}/>')
    modified = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    used = {s.lang for s in ed.articles + ed.briefs}
    langs = "\n".join(f"<dc:language>{x}</dc:language>" for x in [cfg.language] + [x for x in LANGUAGES if x in used and x != cfg.language])
    opf = f'''<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="uid" xml:lang="{cfg.language}">
<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
<dc:identifier id="uid">{uid}</dc:identifier>
<dc:title>{_x(title)}</dc:title>
<dc:creator>{_x(cfg.name)}</dc:creator>
<dc:publisher>{_x(cfg.name)}</dc:publisher>
{langs}
<dc:date>{day}</dc:date>
<dc:subject>Periodical</dc:subject>
<meta property="dcterms:modified">{modified}</meta>
<meta name="cover" content="cover-img"/>
<meta property="belongs-to-collection" id="series">{_x(cfg.name)}</meta>
<meta refines="#series" property="collection-type">series</meta>
<meta refines="#series" property="group-position">{ed.number}</meta>
<meta name="calibre:series" content="{_x(cfg.name)}"/>
<meta name="calibre:series_index" content="{ed.number}"/>
</metadata>
<manifest>
{chr(10).join(manifest)}
</manifest>
<spine toc="{ids['toc.ncx']}">
{chr(10).join(f'<itemref idref="{ids[s]}"/>' for s in spine)}
</spine>
<guide><reference type="cover" title="Cover" href="cover.xhtml"/><reference type="text" title="Contents" href="front.xhtml"/></guide>
</package>'''
    container = ('<?xml version="1.0"?>\n<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
                 '<rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>'
                 '</rootfiles></container>')

    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with zipfile.ZipFile(tmp, "w") as z:
        z.writestr(zipfile.ZipInfo("mimetype"), "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        z.writestr("META-INF/container.xml", container, compress_type=zipfile.ZIP_DEFLATED)
        z.writestr("OEBPS/content.opf", opf, compress_type=zipfile.ZIP_DEFLATED)
        for name, (data, _) in files.items():
            z.writestr(f"OEBPS/{name}", data, compress_type=zipfile.ZIP_DEFLATED)
    tmp.replace(path)
    return files["images/cover.jpg"][0]
