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
}

CATEGORY_ICON = dict(CATEGORIES)


def icon_for(tool) -> str:
    return ICONS.get(tool.id) or CATEGORY_ICON.get(tool.category, "🛠️")


def register(cls):
    REGISTRY.append(cls())
    return cls


def load_all() -> list[Tool]:
    # les imports enregistrent les outils une seule fois, même si un module a déjà été importé ailleurs
    from . import (  # noqa: F401
        pdf, pdf_extra, images, images_extra, ocr, media, media_extra, documents, documents_extra, text,
        text_extra, devtools, files, files_extra, system, system_extra, utilities, utilities_extra,
        utilities_fr, pdf_more, images_more, media_more, files_more, documents_more, system_more, ai,
        pdf_plus, documents_plus, images_plus, media_plus, system_plus, utilities_plus,
        workflow,  # en dernier : propose les outils déjà enregistrés
    )
    return REGISTRY
