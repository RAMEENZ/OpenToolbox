# -*- mode: python ; coding: utf-8 -*-
# PyInstaller : pyinstaller opentoolbox.spec  (à lancer sur le système cible : Windows, macOS ou Linux)
import sys
from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules

hidden = collect_submodules("yt_dlp") + collect_submodules("opentoolbox.tools") + ["pillow_heif"]
# moteurs d'IA : bibliothèques natives (les modèles se téléchargent à la demande)
# ctranslate2 sans converters ni specs (conversion de modèles, inutile ici) : ils tirent transformers, torch et
# huggingface_hub (bibliothèques réseau), embarqués jusqu'en 1.10.0
hidden += collect_submodules("sherpa_onnx") + collect_submodules(
    "ctranslate2", filter=lambda n: not n.startswith(("ctranslate2.converters", "ctranslate2.specs"))
) + ["sentencepiece", "onnxruntime"]
ai_libs = collect_dynamic_libs("sherpa_onnx") + collect_dynamic_libs("ctranslate2") + collect_dynamic_libs("onnxruntime")

a = Analysis(
    ["opentoolbox/__main__.py"],
    pathex=["."],
    binaries=ai_libs,
    datas=[("opentoolbox/assets", "assets"), ("opentoolbox/i18n/*.json", "opentoolbox/i18n")] + collect_data_files("barcode") + collect_data_files("tzdata")
          + collect_data_files("docx") + collect_data_files("facturx") + collect_data_files("stdnum")
          + collect_data_files("iso4217"),
    hiddenimports=hidden,
    excludes=["tkinter", "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.Qt3DCore",
              "PySide6.QtQuick", "PySide6.QtQml", "PySide6.QtCharts", "PySide6.QtDataVisualization",
              # bibliothèques réseau de Hugging Face, inutilisées (logiciel hors ligne) ; requests reste : factur-x
              # l'importe au chargement (validation par un serveur Saxon local, jamais appelée ici)
              "huggingface_hub", "hf_xet", "httpx2", "fsspec", "transformers", "torch"],
)
pyz = PYZ(a.pure)
MAC = sys.platform == "darwin"
icns = None
if MAC:  # icône macOS fabriquée à partir de l'icône PNG
    import os

    from PIL import Image

    os.makedirs("build", exist_ok=True)
    icns = "build/icon.icns"
    Image.open("opentoolbox/assets/icon-1024.png").save(icns)  # 1024 px : net sur écran Retina

exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="OpenToolbox",
    console=False,
    icon="opentoolbox/assets/icon.ico" if sys.platform == "win32" else icns,
    target_arch="arm64" if MAC else None,
)
coll = COLLECT(exe, a.binaries, a.datas, name="OpenToolbox")

if MAC:
    from opentoolbox import __version__ as APP_VERSION  # sans charger Qt

    app = BUNDLE(
        coll,
        name="OpenToolbox.app",
        icon=icns,
        bundle_identifier="io.github.rameenz.opentoolbox",
        version=APP_VERSION,
        info_plist={
            "CFBundleDisplayName": "OpenToolbox",
            "LSMinimumSystemVersion": "15.0",
            "LSApplicationCategoryType": "public.app-category.productivity",
            "NSHighResolutionCapable": True,
            "NSRequiresAquaSystemAppearance": False,  # suit le mode sombre
            "NSMicrophoneUsageDescription": "Le dictaphone et le test du micro enregistrent le son du micro, sur cet "
                                            "ordinateur uniquement.",
            "NSCameraUsageDescription": "Le test de la webcam affiche l'image de la caméra, sur cet ordinateur "
                                        "uniquement.",
        },
    )
