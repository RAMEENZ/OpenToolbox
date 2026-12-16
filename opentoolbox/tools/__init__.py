"""Registre des outils."""
from __future__ import annotations

from ..core import Tool

REGISTRY: list[Tool] = []

CATEGORIES = [
    ("PDF", "📄"),
    ("Images", "🖼️"),
    ("Vidéo et audio", "🎬"),
    ("Documents", "📝"),
    ("Texte et développement", "⌨️"),
    ("Fichiers", "🗂️"),
    ("Système", "🖥️"),
    ("Utilitaires", "🧰"),
]


ICONS = {
    # PDF
    "pdf-merge": "🧩", "pdf-split": "✂️", "pdf-extract": "📑", "pdf-delete": "🗑️", "pdf-reverse": "🔃",
    "pdf-rotate": "🔄", "pdf-compress": "🗜️", "pdf-protect": "🔒", "pdf-unlock": "🔓", "pdf-to-images": "🖼️",
    "images-to-pdf": "📄", "pdf-text": "🔤", "pdf-metadata": "🕵️", "pdf-info": "ℹ️",
    # Images
    "img-convert": "🔁", "img-resize": "📐", "img-compress": "🗜️", "img-rotate": "🔄", "img-metadata": "📍",
    "img-adjust": "🎨", "img-info": "🔍",
    # Vidéo et audio
    "video-convert": "🎞️", "video-compress": "🗜️", "media-trim": "✂️", "video-extract-audio": "🎵",
    "video-mute": "🔇", "video-replace-audio": "🎼", "video-gif": "🌀", "video-resize": "📐", "video-rotate": "🔄",
    "media-speed": "⏩", "video-merge": "🧩", "video-frames": "📸", "video-subtitles": "💬", "audio-convert": "🎧",
    "audio-clean": "✨", "audio-merge": "🔗", "media-info": "🔍", "video-download": "⬇️",
    # Documents
    "doc-to-pdf": "📄", "doc-convert": "🔁", "pdf-to-word": "📝", "md-to-pdf": "Ⓜ️",
    # Texte et développement
    "json": "🧾", "base64": "🔡", "url": "🔗", "clean-links": "🧹", "case": "🔠", "clean-text": "🧽",
    "lines": "↕️", "word-count": "🔢", "unicode": "🔬", "hash-text": "#️⃣", "jwt": "🎫", "timestamp": "🕒",
    "password": "🔑", "uuid": "🆔", "lorem": "📜", "regex": "🧪", "diff": "⚖️", "color": "🎨", "qrcode": "🔳",
    "hash-files": "🛡️",
    # Fichiers
    "rename": "🏷️", "duplicates": "👯", "zip": "📦", "unzip": "📂", "organize": "🗂️", "storage": "💽",
    # Système
    "keep-awake": "☕", "screen-tests": "🖥️", "disk-speed": "⚡", "net-speed": "📶", "system-info": "🔋",
    "clipboard": "📋", "tts": "🗣️", "network": "🌐",
    # Nouveautés
    "pdf-numbers": "🔢", "pdf-watermark": "💧", "pdf-ocr": "🔎", "img-ocr": "👁️", "img-watermark": "💧",
    "img-collage": "🧱", "img-crop": "✂️", "img-icons": "🧿", "video-contact-sheet": "🎬", "data-convert": "🔀",
    "encrypt": "🔐", "split-file": "🪓",
    # Utilitaires
    "units": "📏", "dates": "📅",
    # v1.3
    "pdf-nup": "🗂️", "pdf-booklet": "📖", "pdf-resize": "📐", "pdf-sign": "✍️", "pdf-extract-images": "🖼️",
    "pdf-edit-meta": "🏷️", "pdf-crop": "✂️", "pdf-blank": "📄", "pdf-grayscale": "⚫", "pdf-flatten": "🧊",
    "pdf-repair": "🩹", "pdf-compare": "🔍",
    "img-gif": "🎞️", "img-split": "🧩", "img-beautify": "✨", "img-svg": "🖌️", "img-filters": "🎨",
    "img-transparent": "🫥", "img-caption": "💬", "img-compare": "🆚", "img-ascii": "🔣", "img-base64": "🧬",
    "img-gallery": "🖼️",
    "video-watermark": "💧", "video-reverse": "⏪", "video-loop": "🔁", "video-stabilize": "📹", "video-denoise": "🌫️",
    "video-fps": "🎚️", "video-fade": "🌗", "video-music": "🎶", "video-slideshow": "📽️", "audio-volume": "🔊",
    "audio-fade": "📉", "audio-pitch": "🎼", "audio-reverse": "🔄", "ringtone": "📳", "audio-waveform": "〰️",
    "audio-tags": "🏷️", "audio-split-silence": "🔪",
    "invoice": "🧾", "text-to-pdf": "📃", "csv-to-xlsx": "📊", "doc-to-text": "📝", "subtitles-edit": "💬",
    "mail-merge": "📨",
    "html-entities": "🔤", "escape": "🛡️", "slug": "🔗", "morse": "📡", "cipher": "🗝️", "roman": "🏛️", "bases": "🔢",
    "number-words": "✍️", "yaml-json": "📑", "sql": "🗄️", "extract": "🧲", "find-replace": "🔁", "spell": "🔠",
    "fancy-text": "💅", "chmod": "🔒", "subnet": "🌐", "http-codes": "📶", "validate": "✅", "encrypt-text": "🔐",
    "cron": "⏰", "fake-data": "🎭", "random": "🎲",
    "folder-compare": "🆚", "empty-folders": "🗑️", "folder-tree": "🌳", "file-type": "🔬", "photos-by-date": "📸",
    "text-encoding": "🔡", "replace-in-files": "🔁", "merge-text": "🧷",
    "processes": "⚙️", "speaker-test": "🔈", "mic-test": "🎙️", "webcam": "📷", "keyboard-test": "⌨️",
    "calculator": "🧮", "everyday-calc": "💶", "loan": "🏦", "timezones": "🕐", "timer": "⏱️", "notes": "🗒️",
    "aspect-ratio": "📐", "barcode": "▮",
    # v1.5
    "income-tax": "🏛️", "mileage": "🚗", "paid-leave": "🏖️", "severance": "📤", "rent-review": "🏠", "bmi": "⚖️",
    "recipe": "🍲",
    "pdf-redact": "⬛", "pdf-to-excel": "📊", "pdf-split-bookmarks": "🔖", "pdf-bookmarks": "🔖", "pdf-form": "📋",
    "id-photo": "🪪", "img-blur": "🫣",
    "screen-record": "⏺️", "dictaphone": "🎙️", "video-timelapse": "⏩",
    "secure-delete": "🔥", "epub": "📚", "startup": "🚀", "workflow": "⛓️",
    "transcribe": "📝", "remove-bg": "✂️", "upscale": "🔍", "translate-files": "🌍", "translate": "🌐",
    # v1.6
    "pdf-insert": "📥", "pdf-header-footer": "🔝", "pdf-annotate": "🖍️", "pdf-verify-signature": "🔏", "pdf-a": "🗄️",
    "doc-scanner": "📷",
    "facturx": "🧾", "doc-compare": "🆚", "sheet-to-pdf": "🖨️", "web-to-pdf": "🌐",
    "img-retouch": "👁️", "favicon": "🔖", "img-colorize": "🎨", "img-erase": "🪄",
    "audio-separate": "🎤", "video-auto-subtitles": "💬", "video-chapters": "📑", "audio-podcast": "🎙️",
    "video-target-size": "🎯", "ai-summarize": "📝",
    "temp-cleaner": "🧹", "installed-apps": "📦", "usb-check": "🔌", "disk-health": "🩺", "wifi-passwords": "📶",
    "unemployment": "💼", "retirement": "👴", "activity-bonus": "💶", "employee-cost": "🧑‍💼", "micro-vs-sasu": "⚖️",
    "property-capital-gain": "🏘️", "notary-fees": "🖋️", "split-expenses": "🤝", "trip-cost": "⛽",
    # v1.11
    "punycode": "🌍", "htpasswd": "🔐", "vcard": "📇", "arithmetic": "➗", "stats": "📊", "resistor": "🌈",
    "physics": "⚛️", "sun-moon": "🌅", "timesheet": "🕘", "ev-cost": "🔌",
}

CATEGORY_ICON = dict(CATEGORIES)


def icon_for(tool) -> str:
    return getattr(tool, "icon", "") or ICONS.get(tool.id) or CATEGORY_ICON.get(tool.category, "🛠️")


def register(cls):
    # un id en double mélangerait favoris, réglages mémorisés et nom MCP des deux outils
    if any(t.id == cls.id for t in REGISTRY):
        raise ValueError(f"identifiant d'outil en double : {cls.id!r}")
    REGISTRY.append(cls())
    return cls


_LOCALIZED = False


def load_all() -> list[Tool]:
    # les imports enregistrent les outils une seule fois, même si un module a déjà été importé ailleurs
    # ordre d'enregistrement = ordre d'affichage dans chaque catégorie (inchangé depuis le découpage par version)
    from .pdf import essentiels as _pdf, pages as _pdf_pages  # noqa: F401
    from .images import essentiels as _img, effets as _img_effets  # noqa: F401
    from .pdf import ocr as _ocr  # noqa: F401
    from .media import essentiels as _media, effets as _media_effets  # noqa: F401
    from .documents import conversion as _doc, creation as _doc_creation  # noqa: F401
    from .texte import essentiels as _txt, outils as _txt_outils, developpement as _dev  # noqa: F401
    from .fichiers import essentiels as _fic, dossiers as _fic_dossiers  # noqa: F401
    from .systeme import essentiels as _sys, materiel as _sys_materiel  # noqa: F401
    from .utilitaires import essentiels as _ut, calculatrices as _ut_calc, calculs_fr as _ut_fr  # noqa: F401
    from .pdf import contenu as _pdf_contenu  # noqa: F401
    from .images import photos as _img_photos  # noqa: F401
    from .media import enregistrement as _media_enr  # noqa: F401
    from .fichiers import effacement as _fic_eff  # noqa: F401
    from .documents import epub as _doc_epub  # noqa: F401
    from .systeme import demarrage as _sys_dem  # noqa: F401
    from . import ai as _ai  # noqa: F401
    from .pdf import edition as _pdf_edition  # noqa: F401
    from .documents import avance as _doc_avance  # noqa: F401
    from .images import retouche as _img_retouche  # noqa: F401
    from .media import ia as _media_ia  # noqa: F401
    from .systeme import maintenance as _sys_maint  # noqa: F401
    from .utilitaires import calculs_fr_social as _ut_social  # noqa: F401
    from .texte import web as _txt_web  # noqa: F401
    from .utilitaires import sciences as _ut_sci, quotidien as _ut_quot  # noqa: F401
    from . import workflow as _workflow  # noqa: F401  (en dernier : propose les outils déjà enregistrés)
    from ..i18n import SOURCE, language, translate_tool

    global _LOCALIZED
    if not _LOCALIZED and language() != SOURCE:
        _LOCALIZED = True
        from .. import ai_models, components

        ai_models.localize()
        components.localize()
    for t in REGISTRY:  # sans effet en français ; une seule fois par outil
        if not t._translated:
            translate_tool(t)
            t._translated = True
    return REGISTRY
