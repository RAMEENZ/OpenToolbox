"""Test de la mise à jour intégrée, sans réseau : téléchargement simulé d'une fausse version (zip ou tar.gz selon le
système), signature du projet (clé de test), empreinte publiée, décompression, mise à jour légère (composants reliés),
acceptation au redémarrage, vrai remplacement par le script ; copie de secours des composants.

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


def test_key():
    """Clé de test : remplace la clé publique du projet le temps du test."""
    import base64

    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

    k = Ed25519PrivateKey.generate()
    updater.PUBLIC_KEY = base64.b64encode(k.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)).decode()
    return lambda name, sha, version="99.0.0": base64.b64encode(k.sign(updater.signed_message(name, sha, version))).decode()


def main() -> int:
    sign = test_key()
    root = Path(tempfile.mkdtemp(prefix="otb-upd-"))
    app = root / ("OpenToolbox.app" if updater.IS_MAC else "OpenToolbox")
    app.mkdir()
    updater.bundle_root = lambda: app
    updater.can_self_update = lambda: None
    data = fake_archive()
    components.urllib.request.urlopen = lambda req, timeout=60: _Response(data)  # pas de réseau
    good = hashlib.sha256(data).hexdigest()
    failures = []

    def release(sha: str, signature: str | None = None, asset: str = updater.ASSET, light: bool = False,
                size: int = len(data)) -> updater.Release:
        return updater.Release(version="99.0.0", notes="", page="", url=f"https://github.com/x/{asset}",
                               size=size, sha256=sha, asset=asset, light=light,
                               signature=sign(asset, sha) if signature is None else signature)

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
    # 2 bis. signature absente, d'une autre clé ou d'un autre fichier : refus, avant tout téléchargement
    other = test_key()
    forged = other(updater.ASSET, good)
    sign = test_key()
    for label, sig in (("sans signature", ""), ("signature d'une autre clé", forged),
                       ("signature d'un autre fichier", sign("autre.zip", good)), ("signature illisible", "@@@"),
                       # ancienne archive signée republiée sous un numéro plus récent
                       ("signature d'une autre version", sign(updater.ASSET, good, "1.0.0")),
                       ("ancien format sans version", sign(updater.ASSET, good, None))):
        try:
            updater.download_and_prepare(QuietJob(lambda j: None), release(good, sig))
            failures.append(f"{label} : mise à jour acceptée")
        except ToolError:
            pass
    # 2 ter. mise à jour légère : application seule + composants de la version installée, reliés
    if updater.APP_ASSET:
        failures += light_test(app, release)
    # 3. dossier déposé à côté de l'application sans passer par la mise à jour : jamais installé
    updater._marker().unlink(missing_ok=True)
    if updater.pending_stage() is not None:
        failures.append("dossier non préparé par l'application accepté")
    # 4. vrai remplacement par le script (PowerShell / sh) lancé comme le fait l'application, après sa « fermeture »
    failures += swap_test()
    # 5. composant dont l'adresse d'origine a disparu : copie de secours, vérifiée par la même empreinte
    failures += mirror_test()
    for f in failures:
        print(f"✖ {f}")
    print("mise à jour : " + ("OK" if not failures else f"{len(failures)} ERREUR(S)"))
    return 1 if failures else 0


def light_test(app: Path, release) -> list[str]:
    import json

    errors = []
    models = app / "models"
    models.mkdir(exist_ok=True)
    (models / "modele.bin").write_bytes(b"poids du modele")
    (app / "components.json").write_text(json.dumps({"format": 1, "components": {"models": "abc"}}))
    real_res = updater.resources_dir
    updater.resources_dir = lambda: app
    data = fake_archive()  # application seule : pas de dossier models
    sha = hashlib.sha256(data).hexdigest()
    try:
        stage = updater.download_and_prepare(QuietJob(lambda j: None),
                                             release(sha, asset=updater.APP_ASSET, light=True))
        linked = stage / "models" / "modele.bin"
        if not linked.is_file() or linked.read_bytes() != b"poids du modele":
            errors.append("mise à jour légère : composants non repris")
        elif not os.path.samefile(linked, models / "modele.bin"):
            errors.append("mise à jour légère : composants copiés au lieu d'être reliés")
        if updater.pending_stage() != stage:
            errors.append("mise à jour légère : version préparée non reconnue")
    except Exception as e:  # noqa: BLE001
        errors.append(f"mise à jour légère refusée : {e}")
    finally:
        updater.resources_dir = real_res
    return errors


def mirror_test() -> list[str]:
    import urllib.error

    payload = b"composant"
    sha = hashlib.sha256(payload).hexdigest()
    url = "https://exemple.invalid/disparu/composant.zip"
    components.SHA256[url] = sha
    asked = []

    def fake(req, timeout=60):
        asked.append(req.full_url)
        if req.full_url == url:
            raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)
        return _Response(payload)

    components.urllib.request.urlopen = fake
    dest = Path(tempfile.mkdtemp(prefix="otb-mirror-")) / "composant.zip"
    try:
        components.download(None, url, dest, "essai")
    except ToolError as e:
        return [f"copie de secours non utilisée : {e}"]
    if asked[-1] != components.mirror_url(url, sha) or dest.read_bytes() != payload:
        return ["copie de secours : mauvaise adresse ou mauvais contenu"]
    return []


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
