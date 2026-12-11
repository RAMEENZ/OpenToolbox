"""Teste l'installation automatique des composants dans un dossier vierge (GitHub Actions : Windows, macOS, Linux)."""
import os
import sys
import tempfile
from pathlib import Path

tmp = Path(tempfile.mkdtemp(prefix="otb-comp-"))
os.environ["XDG_DATA_HOME"] = os.environ["LOCALAPPDATA"] = str(tmp / "data")
os.environ["OPENTOOLBOX_DATA_DIR"] = str(tmp / "data" / "OpenToolbox")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from docx import Document  # noqa: E402

from opentoolbox import components  # noqa: E402
from opentoolbox.core import Job, find_exe  # noqa: E402
from opentoolbox.tools.documents.conversion import soffice_convert  # noqa: E402

job = Job(lambda j: None)
job.logged.connect(lambda m: print(m, flush=True))
for key in ("7zip", "libreoffice"):
    components.COMPONENTS[key].installer(job)
    exe = find_exe(components.COMPONENTS[key].exes[0])
    assert exe, f"{key} installé mais introuvable"
    print(f"✔ {key} : {exe}", flush=True)
src = tmp / "essai.docx"
d = Document()
d.add_heading("Essai de conversion", 0)
d.add_paragraph("Accents : été, Noël, cœur.")
d.save(src)
pdf = soffice_convert(job, src, "pdf", tmp)
print(f"✔ LibreOffice → {pdf.name} ({pdf.stat().st_size} octets)")
assert pdf.stat().st_size > 1000
