"""Check that every page of every EPUB given parses as XHTML: python tests/check_epub.py a.epub b.epub"""
import sys, zipfile
from lxml import etree

bad = 0
for path in sys.argv[1:]:
    z = zipfile.ZipFile(path)
    for n in z.namelist():
        if n.endswith((".xhtml", ".opf", ".ncx")):
            try:
                etree.fromstring(z.read(n))
            except etree.XMLSyntaxError as exc:
                bad += 1
                print(f"{path}: {n}: {exc}")
print("all pages parse" if not bad else f"{bad} broken pages")
sys.exit(1 if bad else 0)
