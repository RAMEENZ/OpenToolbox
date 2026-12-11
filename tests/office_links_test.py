"""LibreOffice ne doit suivre aucun lien d'un document converti : ni adresse web (pistage, fuite d'informations), ni
fichier local ou partage réseau (sous Windows, un chemin \\\\serveur\\partage envoie l'empreinte NTLM de l'utilisateur).

    python tests/office_links_test.py <chemin de soffice, ou dossier de la version compilée>

Documents piégés (DOCX et ODT avec image liée, XLSX avec WEBSERVICE, HTML avec image distante) convertis en PDF par
la fonction d'OpenToolbox (profil durci compris), avec un petit serveur HTTP local qui note toute connexion.
Échoue (code 1) si LibreOffice se connecte, charge une image liée, ou ignore les réglages de sécurité du profil.
"""
from __future__ import annotations

import http.server
import io
import os
import re
import sys
import tempfile
import threading
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["OPENTOOLBOX_DATA_DIR"] = tempfile.mkdtemp(prefix="otb-links-data-")
os.environ["OPENTOOLBOX_NO_MSOFFICE"] = "1"  # LibreOffice seulement

from opentoolbox.core import headless_qt_env  # noqa: E402

headless_qt_env()
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])

from opentoolbox.core import Job  # noqa: E402
from opentoolbox.tools.documents import conversion as documents  # noqa: E402

hits: list[str] = []


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        hits.append(self.path)
        self.send_response(404)
        self.end_headers()

    def log_message(self, *a):
        pass


def png() -> bytes:
    from PIL import Image

    b = io.BytesIO()
    Image.new("RGB", (64, 64), "red").save(b, "PNG")
    return b.getvalue()


def docx_linked(path: Path, url: str) -> None:
    from docx import Document

    d = Document()
    d.add_paragraph("image liée")
    d.add_picture(io.BytesIO(png()))
    tmp = path.with_name("tmp-" + path.name)
    d.save(tmp)
    with zipfile.ZipFile(tmp) as zin, zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zout:
        for it in zin.infolist():
            data = zin.read(it.filename)
            if it.filename == "word/_rels/document.xml.rels":
                data = re.sub(rb'(Type="[^"]+/image" )Target="[^"]+"', rb'\1Target="' + url.encode() +
                              rb'" TargetMode="External"', data)
            elif it.filename == "word/document.xml":
                data = data.replace(b"r:embed=", b"r:link=")
            zout.writestr(it, data)
    tmp.unlink()


def odt_linked(path: Path, url: str) -> None:
    ns = ('xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
          'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0" '
          'xmlns:draw="urn:oasis:names:tc:opendocument:xmlns:drawing:1.0" xmlns:xlink="http://www.w3.org/1999/xlink" '
          'xmlns:svg="urn:oasis:names:tc:opendocument:xmlns:svg-compatible:1.0"')
    content = (f'<?xml version="1.0" encoding="UTF-8"?><office:document-content {ns} office:version="1.3">'
               f'<office:body><office:text><text:p>odt<draw:frame svg:width="2cm" svg:height="2cm">'
               f'<draw:image xlink:href="{url}" xlink:type="simple" xlink:show="embed" xlink:actuate="onLoad"/>'
               f'</draw:frame></text:p><text:section text:name="s"><text:section-source xlink:href="{url}.odt" '
               f'xlink:type="simple"/></text:section></office:text></office:body></office:document-content>')
    manifest = ('<?xml version="1.0" encoding="UTF-8"?><manifest:manifest '
                'xmlns:manifest="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0" manifest:version="1.3">'
                '<manifest:file-entry manifest:full-path="/" '
                'manifest:media-type="application/vnd.oasis.opendocument.text"/>'
                '<manifest:file-entry manifest:full-path="content.xml" manifest:media-type="text/xml"/>'
                '</manifest:manifest>')
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(zipfile.ZipInfo("mimetype"), "application/vnd.oasis.opendocument.text")
        z.writestr("content.xml", content)
        z.writestr("META-INF/manifest.xml", manifest)


def xlsx_webservice(path: Path, url: str) -> None:
    from openpyxl import Workbook

    wb = Workbook()
    wb.active["A1"] = f'=WEBSERVICE("{url}")'
    wb.save(path)


def html_linked(path: Path, url: str) -> None:
    path.write_text(f'<html><body><p>html</p><img src="{url}"><style>@import "{url}.css";</style></body></html>',
                    encoding="utf-8")


def images_in(pdf: Path) -> int:
    from pypdf import PdfReader

    return sum(len(p.images) for p in PdfReader(pdf).pages)


def main() -> int:
    soffice = sys.argv[1] if len(sys.argv) > 1 else ""
    if Path(soffice).is_dir():  # version compilée (dist/OpenToolbox ou OpenToolbox.app) : son LibreOffice intégré
        from opentoolbox.components import _find_soffice

        root = Path(soffice) / ("Contents/Resources" if soffice.rstrip("/\\").endswith(".app") else "")
        soffice = _find_soffice(root / "libreoffice") or ""
    if not Path(soffice).is_file():
        print("usage : python tests/office_links_test.py <soffice, ou dossier de la version compilée>")
        return 2
    documents.require_exe = lambda *_a, **_k: soffice  # le LibreOffice à tester
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    web = f"http://127.0.0.1:{srv.server_address[1]}/piege"
    work = Path(tempfile.mkdtemp(prefix="otb-links-"))
    local_img = work / "locale.png"
    local_img.write_bytes(png())
    failures = []
    makers = {"docx": docx_linked, "odt": odt_linked, "xlsx": xlsx_webservice, "html": html_linked}
    for where, url in (("web", web), ("fichier local", local_img.as_uri())):
        for ext, make in makers.items():
            hits.clear()
            src = work / f"{ext}-{where.split()[0]}.{ext}"
            make(src, url)
            out = work / f"sortie-{src.stem}"
            out.mkdir()
            pdf = documents.soffice_convert(Job(lambda j: None), src, "pdf", out)
            n = images_in(pdf)
            print(f"{src.name:18s} requêtes={len(hits)} images={n}")
            if hits:
                failures.append(f"{src.name} : connexion à {hits}")
            if n:
                failures.append(f"{src.name} : image liée chargée ({where})")
    # réglages du profil durci reconnus par cette version de LibreOffice (sinon ils seraient ignorés sans bruit)
    seen: dict[str, str] = {}
    real_harden = documents.harden_profile

    def spy(profile: Path) -> None:
        real_harden(profile)
        seen["dir"] = str(profile)

    documents.harden_profile = spy
    orig_exec = Job.exec_cmd

    def exec_and_read(self, args, *a, **k):
        r = orig_exec(self, args, *a, **k)
        xcu = Path(seen["dir"]) / "user" / "registrymodifications.xcu"
        seen["xcu"] = xcu.read_text(encoding="utf-8") if xcu.is_file() else ""
        return r

    Job.exec_cmd = exec_and_read
    src = work / "controle.html"
    html_linked(src, web)
    out = work / "sortie-controle"
    out.mkdir()
    documents.soffice_convert(Job(lambda j: None), src, "pdf", out)
    for key, value in (("DisableMacrosExecution", "true"), ("MacroSecurityLevel", "3"),
                       ("BlockUntrustedRefererLinks", "true")):
        if not re.search(rf'oor:name="{key}"[^>]*><value>{value}</value>', seen.get("xcu", "")):
            failures.append(f"réglage {key}={value} absent du profil après la conversion (ignoré par LibreOffice ?)")
    srv.shutdown()
    for f in failures:
        print(f"✖ {f}")
    print("liens des documents : " + ("OK" if not failures else f"{len(failures)} ERREUR(S)"))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
