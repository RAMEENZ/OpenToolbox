"""Régénère docs/banner.png (nombre d'outils et capture de l'accueil à jour) : python packaging/make_banner.py docs/banner.png"""
import sys
from pathlib import Path
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import (QImage, QPainter, QLinearGradient, QColor, QFont, QPolygonF, QTransform, QPainterPath, QBrush, QPen, QPixmap)
from PySide6.QtCore import QPointF, QRectF, Qt
app = QApplication([])
app.setApplicationName("OpenToolbox-banniere"); app.setOrganizationName("OpenToolbox-banniere")  # réglages vierges
from opentoolbox.theme import apply_theme, prefs
from opentoolbox.app import MainWindow, resource
from opentoolbox.tools import load_all
prefs().set("theme", "light"); apply_theme(app)
for tid in ("pdf-merge", "transcribe", "img-erase", "facturx"):
    prefs().toggle_favorite(tid)
for tid in ("doc-scanner", "ai-summarize", "audio-separate", "pdf-redact"):
    prefs().add_recent(tid)
w = MainWindow(); w.resize(1280, 840); w.show(); app.processEvents(); w.home.rebuild_quick(); app.processEvents()
shot = w.grab().toImage()
n = len(load_all())
W, H = 1280, 640
img = QImage(W, H, QImage.Format.Format_ARGB32); p = QPainter(img); p.setRenderHint(QPainter.RenderHint.Antialiasing); p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
g = QLinearGradient(0, 0, W, H); g.setColorAt(0, QColor("#4f46e5")); g.setColorAt(1, QColor("#9333ea")); p.fillRect(img.rect(), g)
# capture en perspective à droite
src = QPolygonF([QPointF(0, 0), QPointF(shot.width(), 0), QPointF(shot.width(), shot.height()), QPointF(0, shot.height())])
dst = QPolygonF([QPointF(600, 170), QPointF(1400, 95), QPointF(1460, 760), QPointF(640, 760)])
t = QTransform(); QTransform.quadToQuad(src, dst, t)
p.save(); p.setTransform(t)
path = QPainterPath(); path.addRoundedRect(QRectF(0, 0, shot.width(), shot.height()), 18, 18)
p.setClipPath(path); p.drawImage(0, 0, shot); p.restore()
# logo, titre, texte
icon = QPixmap(str(resource("icon.png")))
p.drawPixmap(QRectF(75, 118, 84, 84), icon, QRectF(icon.rect()))
f = QFont("Segoe UI", 52, QFont.Weight.Bold); p.setFont(f); p.setPen(QColor("white"))
p.drawText(QRectF(66, 222, 620, 96), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, "OpenToolbox")
f = QFont("Segoe UI", 22); p.setFont(f); p.setPen(QColor(255, 255, 255, 225))
p.drawText(QRectF(70, 322, 470, 140), Qt.AlignmentFlag.AlignLeft | Qt.TextFlag.TextWordWrap,
           f"{n} outils pour vos PDF, images, vidéos, documents et fichiers, avec IA hors ligne.")
f = QFont("Segoe UI", 15, QFont.Weight.DemiBold); p.setFont(f)
x = 70
for label in ("Gratuit", "100 % local", "Linux · Windows"):
    tw = p.fontMetrics().horizontalAdvance(label) + 36
    r = QRectF(x, 480, tw, 40); p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(255, 255, 255, 46)); p.drawRoundedRect(r, 20, 20)
    p.setPen(QColor("white")); p.drawText(r, Qt.AlignmentFlag.AlignCenter, label); x += tw + 12
p.end()
img.save(sys.argv[1]); print("bannière :", n, "outils")
from PySide6.QtCore import QSettings; QSettings().clear()
