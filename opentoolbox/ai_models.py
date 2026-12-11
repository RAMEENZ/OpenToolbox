"""Modèles d'IA téléchargeables (transcription, détourage, agrandissement, traduction).

Les moteurs (onnxruntime, sherpa-onnx, ctranslate2, sentencepiece) sont livrés avec l'application ; seuls les
modèles, des fichiers de données, sont téléchargés à la demande dans le dossier de l'utilisateur
(~/.local/share/OpenToolbox/models ou %LOCALAPPDATA%\\OpenToolbox\\models). Tout s'exécute ensuite hors ligne.
"""
from __future__ import annotations

import shutil
import tempfile
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from .checksums import HF_REVISIONS
from .core import Job, ToolError, data_dir, human_size, resources_dir

HF = "https://huggingface.co"
WHISPER_URL = HF + "/csukuangfj/sherpa-onnx-whisper-{m}/resolve/{rev}/{m}-{part}"
VAD_URL = "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/silero_vad.onnx"
REMBG_URL = "https://github.com/danielgatis/rembg/releases/download/v0.0.0/{}.onnx"
ESRGAN_URL = HF + f"/julienkay/Real-ESRGAN-onnx/resolve/{HF_REVISIONS['Real-ESRGAN-onnx']}/onnx/{{}}.onnx"
LAMA_URL = HF + f"/Carve/LaMa-ONNX/resolve/{HF_REVISIONS['LaMa-ONNX']}/lama_fp32.onnx"
# paquets Argos Translate à des adresses versionnées (plus de lecture de l'index en ligne)
ARGOS_VERSIONS = {("nl", "en"): "1_8", ("en", "nl"): "1_8", ("en", "fr"): "1_9", ("en", "de"): "1_3",
                  ("en", "it"): "1_0", ("en", "pt"): "1_9", ("en", "es"): "1_0", ("fr", "en"): "1_9",
                  ("de", "en"): "1_3", ("it", "en"): "1_0", ("pt", "en"): "1_9", ("es", "en"): "1_9"}
ARGOS_URL = "https://argos-net.com/v1/translate-{}_{}-{}.argosmodel"
# modèles livrés avec l'application (dossier « models » à côté de l'exécutable) : rien à télécharger
BUNDLED = ("whisper-base", "rembg-silueta", "esrgan-general", "esrgan-photo", "esrgan-anime", "lama", "ddcolor",
           "qwen-0.5b", "argos-fr-en", "argos-en-fr")
# mdx-vocals (Kim_Vocal_2) n'est PAS livré : son auteure ne publie aucune licence, donc aucun droit de redistribution.
# Il est téléchargé à la demande depuis le dépôt public d'Ultimate Vocal Remover, comme le fait UVR lui-même.
DDCOLOR_URL = ("https://qaihub-public-assets.s3.us-west-2.amazonaws.com/qai-hub-models/models/ddcolor/releases/"
               "v0.68.0/ddcolor-onnx-float.zip")
MDX_URL = "https://github.com/TRvlvr/model_repo/releases/download/all_public_uvr_models/{}.onnx"
QWEN_URL = HF + "/jncraton/Qwen2.5-{}-Instruct-ct2-int8/resolve/{}/{}"
QWEN_FILES = ("config.json", "generation_config.json", "model.bin", "tokenizer.json", "tokenizer_config.json",
              "vocabulary.json")


def models_dir() -> Path:
    return data_dir() / "models"


@dataclass
class Model:
    key: str
    name: str
    use: str
    size: str
    files: list[tuple[str, str]] = field(default_factory=list)  # (url, chemin relatif dans le dossier du modèle)
    custom: Callable[["Model", Job, Path], None] | None = None  # installation particulière (archives…)
    marker: str = ""  # fichier dont la présence indique une installation complète (installations particulières)
    auto: bool = False
    credit: str = ""

    def path(self) -> Path:
        built_in = resources_dir() / "models" / self.key
        return built_in if built_in.is_dir() else models_dir() / self.key

    @property
    def bundled(self) -> bool:
        return (resources_dir() / "models" / self.key).is_dir()

    def installed(self) -> bool:
        if self.custom:
            return (self.path() / self.marker).is_file()
        return all((self.path() / rel).is_file() for _, rel in self.files)

    def disk_size(self) -> int:
        p = self.path()
        return sum(f.stat().st_size for f in p.rglob("*") if f.is_file()) if p.is_dir() else 0

    def installer(self, job: Job) -> None:
        from .components import download

        models_dir().mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="otb-model-", dir=models_dir()) as tmp:
            stage = Path(tmp) / self.key
            stage.mkdir()
            if self.custom:
                self.custom(self, job, stage)
            else:
                for i, (url, rel) in enumerate(self.files):
                    job.segment(i, len(self.files))
                    download(job, url, stage / rel, f"{self.name} ({i + 1}/{len(self.files)})")
            # remplacement d'un seul coup : jamais de modèle à moitié installé
            if self.path().exists():
                import sys

                ai = sys.modules.get("opentoolbox.tools.ai")
                if ai:
                    ai.forget(self.key)  # sous Windows, un modèle chargé verrouille ses fichiers
                shutil.rmtree(self.path(), ignore_errors=True)
                if self.path().exists():
                    raise ToolError(f"« {self.name} » est en cours d'utilisation : fermez les outils d'IA ouverts "
                                    "puis réessayez.")
            stage.rename(self.path())

    def remove(self) -> None:
        import sys

        if self.bundled:
            raise ToolError(f"« {self.name} » est livré avec l'application : il ne peut pas être supprimé.")
        ai = sys.modules.get("opentoolbox.tools.ai")
        if ai:
            ai.forget(self.key)  # libère la mémoire (et le fichier, sous Windows)
        shutil.rmtree(self.path(), ignore_errors=True)

    def file(self, rel: str) -> str:
        return str(self.path() / rel)


# --------------------------------------------------------------------------- traduction (Argos Translate)

LANGS = {"fr": "français", "en": "anglais", "es": "espagnol", "de": "allemand", "it": "italien", "pt": "portugais",
         "nl": "néerlandais"}


def _argos_install(model: Model, job: Job, stage: Path) -> None:
    from .components import download

    src, dst = model.key.split("-")[1:3]
    link = ARGOS_URL.format(src, dst, ARGOS_VERSIONS[(src, dst)])
    arc = download(job, link, stage.parent / "pkg.zip", model.name)
    job.log("Décompression…")
    root = stage.resolve()
    with zipfile.ZipFile(arc) as z:
        names = z.namelist()
        prefix = next((n[: -len("model/model.bin")] for n in names if n.endswith("model/model.bin")), None)
        if prefix is None or prefix + "sentencepiece.model" not in names:
            raise ToolError("archive de traduction inattendue (modèle ou sentencepiece introuvable).")
        for n in names:
            if n.endswith("/") or not (n.startswith(prefix + "model/") or n == prefix + "sentencepiece.model"):
                continue
            dest = (stage / n[len(prefix):]).resolve()
            if not dest.is_relative_to(root):  # « ../ » dans un nom : l'archive tenterait d'écrire ailleurs
                raise ToolError(f"archive de traduction suspecte ({n}) : installation refusée.")
            dest.parent.mkdir(parents=True, exist_ok=True)
            with z.open(n) as s, open(dest, "wb") as d:
                shutil.copyfileobj(s, d)
    (stage / "version.txt").write_text(ARGOS_VERSIONS[(src, dst)].replace("_", "."), encoding="utf-8")
    arc.unlink(missing_ok=True)


def _ddcolor_install(model: Model, job: Job, stage: Path) -> None:
    """Archive Qualcomm AI Hub : le réseau (.onnx) et ses poids (.data) doivent rester côte à côte."""
    from .components import download

    arc = download(job, DDCOLOR_URL, stage.parent / "ddcolor.zip", model.name)
    job.log("Décompression…")
    with zipfile.ZipFile(arc) as z:
        for n in z.namelist():
            base = n.rsplit("/", 1)[-1]
            if base in ("ddcolor.onnx", "ddcolor.data"):
                with z.open(n) as s, open(stage / base, "wb") as d:
                    shutil.copyfileobj(s, d)
    if not (stage / "ddcolor.onnx").is_file() or not (stage / "ddcolor.data").is_file():
        raise ToolError("archive de colorisation inattendue (modèle introuvable).")
    arc.unlink(missing_ok=True)


# --------------------------------------------------------------------------- catalogue


def _whisper(m: str, label: str, size: str) -> Model:
    rev = HF_REVISIONS[f"sherpa-onnx-whisper-{m}"]
    return Model(f"whisper-{m}", f"Whisper {label}", "transcription de la parole (99 langues)", size,
                 [(WHISPER_URL.format(m=m, rev=rev, part="encoder.int8.onnx"), "encoder.onnx"),
                  (WHISPER_URL.format(m=m, rev=rev, part="decoder.int8.onnx"), "decoder.onnx"),
                  (WHISPER_URL.format(m=m, rev=rev, part="tokens.txt"), "tokens.txt"),
                  (VAD_URL, "silero_vad.onnx")],
                 credit="OpenAI Whisper (MIT), sherpa-onnx (Apache 2.0)")


MODELS: dict[str, Model] = {}
for _m in (
    _whisper("tiny", "très rapide", "≈ 100 Mo"),
    _whisper("base", "rapide", "≈ 155 Mo"),
    _whisper("small", "précis", "≈ 360 Mo"),
    _whisper("turbo", "très précis (lent sans carte graphique)", "≈ 1 Go"),
    Model("rembg-silueta", "Détourage rapide", "retirer l'arrière-plan d'une photo", "≈ 43 Mo",
          [(REMBG_URL.format("silueta"), "model.onnx")], credit="U²-Net (Apache 2.0), rembg"),
    Model("rembg-isnet", "Détourage précis", "retirer l'arrière-plan d'une photo", "≈ 170 Mo",
          [(REMBG_URL.format("isnet-general-use"), "model.onnx")], credit="IS-Net / DIS (Apache 2.0), rembg"),
    Model("esrgan-general", "Agrandissement rapide", "agrandir une image ×2 ou ×4", "≈ 2 Mo",
          [(ESRGAN_URL.format("realesr-general-x4v3"), "model.onnx")], auto=True, credit="Real-ESRGAN (BSD-3)"),
    Model("esrgan-photo", "Agrandissement haute qualité", "agrandir une photo ×2 ou ×4", "≈ 32 Mo",
          [(ESRGAN_URL.format("RealESRGAN_x4plus"), "model.onnx")], credit="Real-ESRGAN (BSD-3)"),
    Model("esrgan-anime", "Agrandissement dessins", "agrandir dessins, BD, illustrations", "≈ 9 Mo",
          [(ESRGAN_URL.format("RealESRGAN_x4plus_anime_6B"), "model.onnx")], credit="Real-ESRGAN (BSD-3)"),
    Model("lama", "Gomme magique", "effacer un objet ou une personne d'une photo", "≈ 210 Mo",
          [(LAMA_URL, "lama.onnx")], credit="LaMa (Apache 2.0), conversion ONNX Carve"),
    Model("ddcolor", "Colorisation", "coloriser une photo en noir et blanc", "≈ 210 Mo", custom=_ddcolor_install,
          marker="ddcolor.onnx", credit="DDColor (Apache 2.0), Qualcomm AI Hub"),
    Model("mdx-vocals", "Séparation voix / musique", "isoler la voix ou la musique d'un morceau", "≈ 67 Mo",
          [(MDX_URL.format("Kim_Vocal_2"), "model.onnx")], credit="Kim Vocal 2 (MDX-Net), Ultimate Vocal Remover"),
    Model("qwen-0.5b", "Résumé rapide", "résumer un texte (modèle compact)", "≈ 510 Mo",
          [(QWEN_URL.format("0.5B", HF_REVISIONS["Qwen2.5-0.5B-Instruct-ct2-int8"], f), f) for f in QWEN_FILES], credit="Qwen2.5 0.5B Instruct (Apache 2.0)"),
    Model("qwen-1.5b", "Résumé précis", "résumer un texte (meilleure qualité, plus lent)", "≈ 1,6 Go",
          [(QWEN_URL.format("1.5B", HF_REVISIONS["Qwen2.5-1.5B-Instruct-ct2-int8"], f), f) for f in QWEN_FILES], credit="Qwen2.5 1.5B Instruct (Apache 2.0)"),
):
    MODELS[_m.key] = _m
for _a, _b in (("fr", "en"), ("en", "fr"), ("en", "es"), ("es", "en"), ("en", "de"), ("de", "en"), ("en", "it"),
               ("it", "en"), ("en", "pt"), ("pt", "en"), ("en", "nl"), ("nl", "en")):
    MODELS[f"argos-{_a}-{_b}"] = Model(f"argos-{_a}-{_b}", f"Traduction {LANGS[_a]} → {LANGS[_b]}",
                                       "traduction hors ligne", "≈ 100 Mo", custom=_argos_install,
                                       marker="sentencepiece.model", credit="Argos Translate / OPUS-MT (MIT, CC-BY)")


def model(key: str) -> Model:
    if key not in MODELS:
        raise ToolError(f"modèle inconnu : {key}")
    return MODELS[key]


def require(key: str) -> Model:
    m = model(key)
    if not m.installed():
        raise ToolError(f"le modèle « {m.name} » ({m.size}) n'est pas installé : Aide › Composants, "
                        "ou relancez l'outil depuis l'application pour l'installer.")
    return m


def installed_summary() -> str:
    ms = [m for m in MODELS.values() if m.installed()]
    return ", ".join(f"{m.name} ({human_size(m.disk_size())})" for m in ms) or "aucun"
