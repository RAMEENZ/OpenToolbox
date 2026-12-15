"""Documents (v1.5) : créer un livre numérique EPUB à partir de Markdown, de texte ou de HTML."""
from __future__ import annotations

import datetime as dt
import html
import mimetypes
import re
import urllib.parse
import uuid
import zipfile
from pathlib import Path

from ...core import BatchTool, Opt, ToolError, safe_name, unique_path
from .. import register
from ...i18n import tr

CAT = "Documents"

EPUB_CSS = """body { font-family: serif; line-height: 1.5; margin: 0 4%; }
h1, h2, h3 { font-family: sans-serif; line-height: 1.2; page-break-after: avoid; }
h1 { margin-top: 2em; } p { margin: 0 0 .6em; text-align: justify; }
img { max-width: 100%; height: auto; } pre, code { font-family: monospace; font-size: .9em; white-space: pre-wrap; }
blockquote { margin-left: 1.5em; color: #444; font-style: italic; }
table { border-collapse: collapse; } td, th { border: 1px solid #999; padding: .2em .4em; }
"""

XHTML = """<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" xml:lang="{lang}" lang="{lang}">
<head><meta charset="utf-8"/><title>{title}</title><link rel="stylesheet" type="text/css" href="style.css"/></head>
<body>
{body}
</body>
</html>
"""


def source_html(path: Path) -> str:
    ext = path.suffix.lower()
    if ext in (".md", ".markdown"):
        from .conversion import markdown_document

        return markdown_document(path).toHtml()
    from ..fichiers.dossiers import read_text_any

    text, _ = read_text_any(path)
    if ext in (".html", ".htm", ".xhtml"):
        return text
    paras = re.split(r"\n\s*\n", text.strip())
    return "<body>" + "".join(f"<p>{html.escape(p).replace(chr(10), '<br/>')}</p>" for p in paras) + "</body>"


def clean_tree(body):
    """Nettoie le HTML (notamment celui de Qt) : scripts, styles internes, propriétés « -qt- »."""
    for bad in body.xpath(".//script|.//style|.//meta|.//link|.//head|.//iframe|.//object|.//embed|.//form"
                          "|.//base"):
        bad.drop_tree()
    for a in body.xpath(".//*[@href]"):  # liens « javascript: » ou « data: » : retirés
        if re.match(r"\s*(javascript|vbscript|data):", a.get("href") or "", re.I):
            del a.attrib["href"]
    for el in body.iter():
        if not isinstance(el.tag, str):
            continue
        st = (el.get("style") or "").replace(" ", "").lower()
        if el.tag == "span" and st:  # Qt exprime gras, italique et code par des styles : balises sémantiques
            if "font-family:" in st and "mono" in st:
                el.tag = "code"
            elif "font-weight:" in st and re.search(r"font-weight:(6|7|8|9)00|font-weight:bold", st):
                el.tag = "b"
                if "font-style:italic" in st:
                    el.tag = "i"
                    b = el.makeelement("b", {})
                    b.text, el.text = el.text, None
                    for c in list(el):
                        b.append(c)
                    el.append(b)
            elif "font-style:italic" in st:
                el.tag = "i"
            elif "text-decoration:line-through" in st:
                el.tag = "s"
        # les styles de mise en page (polices, tailles, marges) sont laissés à la liseuse
        el.attrib.pop("style", None)
        if el.tag == "p" and el.get("align") not in (None, "center", "right"):
            del el.attrib["align"]
        for a in list(el.attrib):
            if a.startswith("on") or ":" in a:
                del el.attrib[a]


_XML_BAD = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")


def chapters_from(path: Path, split_h1: bool) -> list[tuple[str, list, Path]]:
    """[(titre, éléments, dossier des images)] pour un fichier source."""
    import lxml.html

    # caractères interdits en XML (contrôle, octet nul, demi-caractères UTF-16) : un EPUB est du XHTML
    src = _XML_BAD.sub("", source_html(path) or "")
    doc = lxml.html.document_fromstring(src if src.strip() else "<p></p>")
    body = doc.find("body")
    if body is None:
        body = doc
    clean_tree(body)
    chapters: list[tuple[str, list, Path]] = []
    cur: list = []
    title = path.stem
    if body.text and body.text.strip():
        p = lxml.html.Element("p")
        p.text = body.text
        cur.append(p)
    for el in list(body):
        if not isinstance(el.tag, str):
            continue
        if split_h1 and el.tag == "h1":
            if cur and any((e.text_content() or "").strip() or e.tag == "img" or e.xpath(".//img") for e in cur):
                chapters.append((title, cur, path.parent))
            cur = []
            title = " ".join((el.text_content() or "").split()) or path.stem
        elif not cur and el.tag == "h1":
            title = " ".join((el.text_content() or "").split()) or path.stem
        cur.append(el)
    if cur:
        chapters.append((title, cur, path.parent))
    return chapters


def _is_image(f: Path) -> bool:
    if f.suffix.lower() not in (".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg"):
        return False
    if f.suffix.lower() == ".svg":
        return b"<svg" in f.read_bytes()[:4096]
    from PIL import Image

    try:
        with Image.open(f) as im:
            im.verify()
        return True
    except Exception:  # noqa: BLE001
        return False


@register
class MakeEpub(BatchTool):
    id = "epub"
    name = "Créer un livre numérique (EPUB)"
    category = CAT
    description = ("Assemble des fichiers Markdown, texte ou HTML en un livre EPUB lisible sur liseuse, tablette ou "
                   "téléphone, avec table des matières et couverture.")
    keywords = "epub livre numérique ebook liseuse kobo kindle markdown chapitres roman publier"
    extensions = ("md", "markdown", "txt", "html", "htm", "xhtml")
    combine = True
    run_label = "Créer le livre"
    options = [
        Opt("title", "Titre", "str", "", placeholder="nom du premier fichier"),
        Opt("author", "Auteur", "str", ""),
        Opt("lang", "Langue", "choice", "fr", [("fr", "Français"), ("en", "Anglais"), ("es", "Espagnol"),
                                               ("de", "Allemand"), ("it", "Italien")]),
        Opt("cover", "Image de couverture (facultatif)", "file", "", file_filter="Images (*.jpg *.jpeg *.png)"),
        Opt("split", "Un chapitre par titre de niveau 1 (# Titre)", "bool", True,
            help="Sinon, un chapitre par fichier."),
    ]

    def process_all(self, job, paths, o, out):
        from lxml import etree

        title = o["title"].strip() or paths[0].stem
        lang = o["lang"]
        uid = f"urn:uuid:{uuid.uuid4()}"
        chapters = []
        for k, p in enumerate(paths):
            job.check()
            job.fraction(k / len(paths) * 0.5)
            chapters += chapters_from(p, o["split"])
        if not chapters:
            raise ToolError(tr("aucun contenu trouvé."))
        images: dict[Path, str] = {}  # fichier source → nom dans l'EPUB
        docs = []
        for n, (ctitle, els, base) in enumerate(chapters, 1):
            dropped: set = set()  # images retirées qui sont elles-mêmes des éléments du chapitre

            def drop(img):
                dropped.add(id(img))  # noqa: B023 (appelée dans la même itération)
                img.drop_tree()

            for img in [i for e in els for i in ([e] if e.tag == "img" else e.xpath(".//img"))]:
                src = (img.get("src") or "").strip()
                if not src or re.match(r"^[a-z]+:", src) and not src.startswith("file:"):
                    if src.startswith(("http:", "https:")):
                        drop(img)  # un EPUB ne doit pas dépendre d'Internet
                    continue
                raw = src.removeprefix("file://").split("#")[0].split("?")[0]
                if re.match(r"^/[A-Za-z]:", raw):  # file:///C:/… (Windows)
                    raw = raw[1:]
                # les chemins d'images sont des URL : « mes%20photos/plage.jpg » désigne « mes photos/plage.jpg »
                cands = [base / raw, base / urllib.parse.unquote(raw)]
                f = next((c.resolve() for c in cands if c.is_file()), None)
                if f is None:
                    job.log(tr("⚠ image introuvable, ignorée : {unquote_src}", unquote_src=urllib.parse.unquote(src)))
                    drop(img)
                    continue
                # un document reçu ne doit pas pouvoir glisser n'importe quel fichier de l'ordinateur dans le livre :
                # seulement de vraies images, rangées avec le document (son dossier ou le dossier parent)
                if not f.is_relative_to(base.resolve().parent) or not _is_image(f):
                    job.log(tr("⚠ image ignorée (hors du dossier du document, ou pas une image) : {name}", name=f.name))
                    drop(img)
                    continue
                if f not in images:
                    images[f] = f"images/img{len(images) + 1}{f.suffix.lower()}"
                img.set("src", images[f])
                img.set("alt", (img.get("alt") or "").strip())
            body = "\n".join(etree.tostring(e, method="xml", encoding="unicode") for e in els if id(e) not in dropped)
            xhtml = XHTML.format(lang=lang, title=html.escape(ctitle), body=body)
            try:
                etree.fromstring(xhtml.encode("utf-8"))
            except etree.XMLSyntaxError as e:
                raise ToolError(tr("chapitre « {ctitle} » : HTML impossible à convertir ({e}).", ctitle=ctitle, e=e))
            docs.append((f"chap{n:03d}.xhtml", ctitle, xhtml))
        cover = Path(o["cover"]).expanduser() if o["cover"] else None
        if cover and not cover.is_file():
            raise ToolError(tr("image de couverture introuvable : {cover}", cover=cover))
        esc = html.escape
        manifest = ['<item id="css" href="style.css" media-type="text/css"/>',
                    '<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>',
                    '<item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>']
        spine = []
        if cover:
            manifest.append(f'<item id="cover-img" href="images/cover{cover.suffix.lower()}" '
                            f'media-type="{mimetypes.guess_type(cover.name)[0] or "image/jpeg"}" properties="cover-image"/>')
            manifest.append('<item id="cover" href="cover.xhtml" media-type="application/xhtml+xml"/>')
            spine.append('<itemref idref="cover" linear="yes"/>')
        for i, (href, mt) in enumerate((v, mimetypes.guess_type(v)[0] or "image/png") for v in images.values()):
            manifest.append(f'<item id="img{i + 1}" href="{href}" media-type="{mt}"/>')
        for i, (fname, _, _) in enumerate(docs, 1):
            manifest.append(f'<item id="c{i}" href="{fname}" media-type="application/xhtml+xml"/>')
            spine.append(f'<itemref idref="c{i}"/>')
        now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        opf = f"""<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="uid" xml:lang="{lang}">
<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
<dc:identifier id="uid">{uid}</dc:identifier><dc:title>{esc(title)}</dc:title><dc:language>{lang}</dc:language>
{f"<dc:creator>{esc(o['author'])}</dc:creator>" if o["author"].strip() else ""}
<meta property="dcterms:modified">{now}</meta>{'<meta name="cover" content="cover-img"/>' if cover else ""}
</metadata>
<manifest>{"".join(manifest)}</manifest>
<spine toc="ncx">{"".join(spine)}</spine>
</package>"""
        nav_items = "".join(f'<li><a href="{f}">{esc(t)}</a></li>' for f, t, _ in docs)
        nav = XHTML.format(lang=lang, title=tr("Table des matières"),
                           body=tr('<nav epub:type="toc" id="toc"><h1>Table des matières</h1><ol>{nav_items}</ol></nav>', nav_items=nav_items))
        points = "".join(f'<navPoint id="n{i}" playOrder="{i}"><navLabel><text>{esc(t)}</text></navLabel>'
                         f'<content src="{f}"/></navPoint>' for i, (f, t, _) in enumerate(docs, 1))
        ncx = f"""<?xml version="1.0" encoding="utf-8"?>
<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1"><head><meta name="dtb:uid" content="{uid}"/></head>
<docTitle><text>{esc(title)}</text></docTitle><navMap>{points}</navMap></ncx>"""
        dest = unique_path(out / f"{safe_name(title)}.epub")
        with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr(zipfile.ZipInfo("mimetype"), "application/epub+zip", compress_type=zipfile.ZIP_STORED)
            z.writestr("META-INF/container.xml", '<?xml version="1.0"?><container version="1.0" '
                       'xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile '
                       'full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>')
            z.writestr("OEBPS/content.opf", opf)
            z.writestr("OEBPS/nav.xhtml", nav)
            z.writestr("OEBPS/toc.ncx", ncx)
            z.writestr("OEBPS/style.css", EPUB_CSS)
            if cover:
                z.write(cover, f"OEBPS/images/cover{cover.suffix.lower()}")
                z.writestr("OEBPS/cover.xhtml", XHTML.format(
                    lang=lang, title=esc(title),
                    body=f'<div style="text-align:center"><img src="images/cover{cover.suffix.lower()}" '
                         f'alt="{esc(title)}" style="max-height:100%"/></div>'))
            for f, name in images.items():
                z.write(f, f"OEBPS/{name}")
            for fname, _, xhtml in docs:
                z.writestr(f"OEBPS/{fname}", xhtml)
        job.log(tr("{title} : {len_docs} chapitre(s), {len_images} image(s).", title=title, len_docs=len(docs), len_images=len(images)))
        return dest
