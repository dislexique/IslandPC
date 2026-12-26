"""Dynamic Island pour PC.

Installation : pip install PySide6 psutil pynput
Lancement    : python dynamic_island.py   (ou pythonw sous Windows, sans console)

Survol : agrandir | Molette : minuteur +/- 1 min | Clic droit : quitter
"""
import sys
import time
from datetime import datetime

import psutil
from pynput.keyboard import Controller, Key
from PySide6.QtCore import QEasingCurve, QRect, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import QApplication, QWidget

COMPACT = (190, 36)
ALERTE = (320, 48)
OUVERT = (390, 160)
BLANC, GRIS = QColor("white"), QColor("#8e8e93")
VERT, ORANGE, FOND_BOUTON = QColor("#30d158"), QColor("#ff9f0a"), QColor("#1c1c1e")


class Island(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.clavier = Controller()
        self.ouvert = False
        self.alerte = ""
        self.fin_alerte = 0
        self.fin_minuteur = 0
        self.branche = self.secteur()
        self.boutons = {}

        self.anim = QVariantAnimation(self)
        self.anim.setDuration(420)
        courbe = QEasingCurve(QEasingCurve.OutBack)
        courbe.setOvershoot(1.2)  # léger rebond
        self.anim.setEasingCurve(courbe)
        self.anim.valueChanged.connect(self.setGeometry)
        self.setGeometry(self.cible(COMPACT))

        self.tic = QTimer(self)
        self.tic.timeout.connect(self.actualiser)
        self.tic.start(250)

    # --- état ---------------------------------------------------------
    def secteur(self):
        batterie = psutil.sensors_battery()
        return batterie.power_plugged if batterie else None

    def cible(self, taille):
        ecran = QApplication.primaryScreen().availableGeometry()
        largeur, hauteur = taille
        return QRect(ecran.center().x() - largeur // 2, ecran.top() + 8, largeur, hauteur)

    def morpher(self):
        taille = OUVERT if self.ouvert else ALERTE if self.alerte else COMPACT
        self.anim.stop()
        self.anim.setStartValue(self.geometry())
        self.anim.setEndValue(self.cible(taille))
        self.anim.start()

    def notifier(self, texte, duree=3):
        self.alerte = texte
        self.fin_alerte = time.time() + duree
        self.morpher()

    def actualiser(self):
        maintenant = time.time()
        branche = self.secteur()
        if branche != self.branche:
            self.branche = branche
            self.notifier("⚡ En charge" if branche else "🔋 Sur batterie")
        if self.fin_minuteur and maintenant >= self.fin_minuteur:
            self.fin_minuteur = 0
            QApplication.beep()
            self.notifier("⏰ Minuteur terminé", 6)
        if self.alerte and maintenant >= self.fin_alerte:
            self.alerte = ""
            self.morpher()
        self.update()

    def reste(self):
        secondes = max(0, int(self.fin_minuteur - time.time() + 0.99))
        return f"{secondes // 60:02d}:{secondes % 60:02d}"

    # --- dessin -------------------------------------------------------
    def texte(self, p, rect, contenu, taille=11, couleur=BLANC, align=Qt.AlignCenter):
        police = QFont("Segoe UI")
        police.setPointSize(taille)
        police.setWeight(QFont.DemiBold)
        p.setFont(police)
        p.setPen(couleur)
        p.drawText(rect, align, contenu)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("black"))
        rayon = min(self.height() / 2, 38)
        p.drawRoundedRect(self.rect(), rayon, rayon)
        self.boutons = {}

        heure = datetime.now().strftime("%H:%M")
        batterie = psutil.sensors_battery()
        pourcent = f"{batterie.percent:.0f} %" if batterie else "Secteur"
        marge = self.rect().adjusted(18, 0, -18, 0)

        if self.ouvert and self.height() > 120:
            haut = QRect(28, 14, self.width() - 56, 34)
            self.texte(p, haut, heure, 20, align=Qt.AlignLeft | Qt.AlignVCenter)
            self.texte(p, haut, pourcent, 11, VERT, Qt.AlignRight | Qt.AlignVCenter)
            infos = f"CPU {psutil.cpu_percent():.0f} %    RAM {psutil.virtual_memory().percent:.0f} %"
            if self.fin_minuteur:
                infos = f"Minuteur {self.reste()}"
            self.texte(p, QRect(0, 52, self.width(), 24), infos, 10,
                       ORANGE if self.fin_minuteur else GRIS)

            centre = self.width() // 2
            for nom, symbole, x in (("prec", "⏮", -80), ("lecture", "⏯", 0), ("suiv", "⏭", 80)):
                zone = QRect(centre + x - 24, 92, 48, 48)
                p.setPen(Qt.NoPen)
                p.setBrush(FOND_BOUTON)
                p.drawEllipse(zone)
                self.texte(p, zone, symbole, 16)
                self.boutons[nom] = zone
        elif self.alerte:
            self.texte(p, marge, self.alerte, 12)
        else:
            self.texte(p, marge, heure, align=Qt.AlignLeft | Qt.AlignVCenter)
            droite = self.reste() if self.fin_minuteur else pourcent
            self.texte(p, marge, droite, couleur=ORANGE if self.fin_minuteur else VERT,
                       align=Qt.AlignRight | Qt.AlignVCenter)

    # --- interactions -------------------------------------------------
    def enterEvent(self, _):
        self.ouvert = True
        self.morpher()

    def leaveEvent(self, _):
        self.ouvert = False
        self.morpher()

    def mousePressEvent(self, e):
        if e.button() == Qt.RightButton:
            QApplication.quit()
            return
        touches = {"prec": Key.media_previous, "lecture": Key.media_play_pause,
                   "suiv": Key.media_next}
        for nom, zone in self.boutons.items():
            if zone.contains(e.position().toPoint()):
                self.clavier.tap(touches[nom])

    def wheelEvent(self, e):
        pas = 60 if e.angleDelta().y() > 0 else -60
        base = max(self.fin_minuteur, time.time())
        nouvelle_fin = base + pas
        self.fin_minuteur = nouvelle_fin if nouvelle_fin > time.time() + 1 else 0
        self.update()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    island = Island()
    island.show()
    sys.exit(app.exec())
