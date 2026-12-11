"""Test de la mise à jour intégrée, sans réseau : téléchargement simulé d'une fausse version (zip ou tar.gz selon le
système), vérification de l'empreinte publiée, décompression et acceptation au redémarrage.

    python tests/updater_test.py

Échoue (code 1) si une étape ne se comporte pas comme prévu. Lancé par GitHub Actions sous Windows, macOS et Linux.
"""
from __future__ import annotations

import hashlib
import io
import os
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["OPENTOOLBOX_DATA_DIR"] = tempfile.mkdtemp(prefix="otb-upd-data-")

from opentoolbox import components, updater  # noqa: E402
from opentoolbox.core import Job, ToolError  # noqa: E402


def fake_archive() -> bytes:
    """Archive au format publié pour ce système : application + dossier _internal (ou OpenToolbox.app)."""
    files = ({f"OpenToolbox.app/{updater.EXE}": b"nouvelle"} if updater.IS_MAC else
             {f"OpenToolbox/{updater.EXE}": b"nouvelle", "OpenToolbox/_internal/lib.bin": b"x"})
    buf = io.BytesIO()
    if updater.ASSET.endswith(".zip"):
        with zipfile.ZipFile(buf, "w") as z:
            for name, data in files.items():
                z.writestr(name, data)
    else:
        with tarfile.open(fileobj=buf, mode="w:gz") as t:
            for name, data in files.items():
                info = tarfile.TarInfo(name)
                info.size = len(data)
                info.mode = 0o755
                t.addfile(info, io.BytesIO(data))
    return buf.getvalue()


class _Response(io.BytesIO):
    def __init__(self, data: bytes):
        super().__init__(data)
        self.headers = {"Content-Length": str(len(data))}

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


class QuietJob(Job):
    def log(self, msg: str) -> None:
        pass


def main() -> int:
    root = Path(tempfile.mkdtemp(prefix="otb-upd-"))
    app = root / ("OpenToolbox.app" if updater.IS_MAC else "OpenToolbox")
    app.mkdir()
    updater.bundle_root = lambda: app
    updater.can_self_update = lambda: None
    data = fake_archive()
    components.urllib.request.urlopen = lambda req, timeout=60: _Response(data)  # pas de réseau
    good = hashlib.sha256(data).hexdigest()
    failures = []

    def release(sha: str) -> updater.Release:
        return updater.Release(version="99.0.0", notes="", page="", url=f"https://github.com/x/{updater.ASSET}",
                               size=len(data), sha256=sha)

    # 1. empreinte publiée correcte : la version est préparée et acceptée au redémarrage
    try:
        stage = updater.download_and_prepare(QuietJob(lambda j: None), release(good))
        if updater.pending_stage() != stage:
            failures.append("version préparée non reconnue au redémarrage")
    except Exception as e:  # noqa: BLE001
        failures.append(f"mise à jour valide refusée : {e}")
    # 2. empreinte fausse ou absente : refus
    for label, sha in (("empreinte fausse", "0" * 64), ("sans empreinte", "")):
        try:
            updater.download_and_prepare(QuietJob(lambda j: None), release(sha))
            failures.append(f"{label} : mise à jour acceptée")
        except ToolError:
            pass
    # 3. dossier déposé à côté de l'application sans passer par la mise à jour : jamais installé
    updater._marker().unlink(missing_ok=True)
    if updater.pending_stage() is not None:
        failures.append("dossier non préparé par l'application accepté")
    # 4. vrai remplacement par le script (PowerShell / sh) lancé comme le fait l'application, après sa « fermeture »
    failures += swap_test()
    for f in failures:
        print(f"✖ {f}")
    print("mise à jour : " + ("OK" if not failures else f"{len(failures)} ERREUR(S)"))
    return 1 if failures else 0


def swap_test() -> list[str]:
    import subprocess
    import time

    root = Path(tempfile.mkdtemp(prefix="otb-swap-"))
    app, stage = root / "OpenToolbox", root / ".OpenToolbox-mise-a-jour-99.0.0"
    for d, content in ((app, "ancienne"), (stage, "nouvelle")):
        (d / "_internal").mkdir(parents=True)
        (d / "version.txt").write_text(content)
    holder = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(3)"])  # l'application qui se ferme
    updater.bundle_root = lambda: app
    real_getpid = updater.os.getpid
    updater.os.getpid = lambda: holder.pid
    try:
        updater.launch_installer(stage, relaunch=False)
    finally:
        updater.os.getpid = real_getpid
    holder.wait()
    script = updater.updates_dir() / ("installer.ps1" if updater.IS_WINDOWS else "installer.sh")
    deadline = time.time() + 90
    while time.time() < deadline and script.exists():
        time.sleep(0.5)
    if script.exists():
        return ["script de remplacement jamais exécuté"]
    errors = []
    if (app / "version.txt").read_text() != "nouvelle":
        errors.append("dossier de l'application non remplacé")
    if stage.exists() or Path(str(app) + ".ancienne-version").exists():
        errors.append("restes après le remplacement")
    return errors


if __name__ == "__main__":
    sys.exit(main())
