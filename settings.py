"""Settings storage and window for IslandPC."""
import sys
import winreg
from pathlib import Path

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QAbstractButton, QApplication, QComboBox, QDialog, QFrame, QHBoxLayout, QLabel,
    QLineEdit, QListWidget, QPushButton, QSlider, QStackedWidget, QVBoxLayout, QWidget)

DEFAULTS = dict(
    shape="Notch", scale=100, width=240, radius=28, opacity=100, background="Black",
    accent="Auto", duration=420, bounce=True, bars=True,
    open_on="Hover", delay=200, screen=0, offset=0, fullscreen=True,
    track_alerts=True, power_alerts=True, alert_time=3,
    weather=True, system=True, clock24=True, city="Paris", unit="°C")

# (page, key, label, choices: a (min, max) tuple, a list, bool or str)
OPTIONS = [
    ("Appearance", "shape", "Shape", ["Notch", "Pill"]),
    ("Appearance", "scale", "Size (%)", (70, 160)),
    ("Appearance", "width", "Closed width", (180, 420)),
    ("Appearance", "radius", "Corner roundness", (6, 45)),
    ("Appearance", "opacity", "Opacity (%)", (40, 100)),
    ("Appearance", "background", "Background", ["Black", "Graphite", "Midnight"]),
    ("Appearance", "accent", "Accent colour", ["Auto", "Green", "Blue", "Purple", "Pink", "Orange"]),
    ("Animation", "duration", "Duration (ms)", (100, 900)),
    ("Animation", "bounce", "Bounce effect", bool),
    ("Animation", "bars", "Music visualizer", bool),
    ("Behaviour", "open_on", "Open on", ["Hover", "Click"]),
    ("Behaviour", "delay", "Close delay (ms)", (0, 2000)),
    ("Behaviour", "screen", "Screen", "screens"),
    ("Behaviour", "offset", "Horizontal offset", (-800, 800)),
    ("Behaviour", "fullscreen", "Hide in fullscreen", bool),
    ("Alerts", "track_alerts", "New track", bool),
    ("Alerts", "power_alerts", "Charger", bool),
    ("Alerts", "alert_time", "Alert duration (s)", (1, 10)),
    ("Modules", "weather", "Weather tab", bool),
    ("Modules", "system", "System tab", bool),
    ("Modules", "clock24", "24-hour clock", bool),
    ("Modules", "city", "City", str),
    ("Modules", "unit", "Temperature", ["°C", "°F"]),
]

STYLE = """
QDialog { background:#141416; }
QWidget { color:#f2f2f7; font:10pt 'Segoe UI'; }
QListWidget { background:#1c1c1e; border:0; border-radius:14px; padding:8px; outline:0; }
QListWidget::item { padding:10px 12px; border-radius:9px; }
QListWidget::item:selected { background:#0a84ff; color:white; }
QFrame#card { background:#1c1c1e; border-radius:14px; }
QLabel#title { font-size:17pt; font-weight:600; }
QComboBox, QLineEdit, QPushButton { background:#2c2c2e; border:0; border-radius:8px; padding:6px 12px; }
QComboBox QAbstractItemView { background:#2c2c2e; selection-background-color:#0a84ff; }
QSlider::groove:horizontal { height:4px; background:#3a3a3c; border-radius:2px; }
QSlider::sub-page:horizontal { background:#0a84ff; border-radius:2px; }
QSlider::handle:horizontal { background:white; width:16px; margin:-6px 0; border-radius:8px; }
"""

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def load(prefs):
    return {key: prefs.value(key, value, type(value)) for key, value in DEFAULTS.items()}


def autostart_enabled():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            winreg.QueryValueEx(key, "IslandPC")
        return True
    except FileNotFoundError:
        return False


def set_autostart(enabled):
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
        if enabled:
            if getattr(sys, "frozen", False):  # running as the compiled .exe
                command = f'"{sys.executable}"'
            else:
                python = Path(sys.executable).with_name("pythonw.exe")
                command = f'"{python}" "{Path(sys.argv[0]).resolve()}"'
            winreg.SetValueEx(key, "IslandPC", 0, winreg.REG_SZ, command)
        elif autostart_enabled():
            winreg.DeleteValue(key, "IslandPC")


class Toggle(QAbstractButton):
    def __init__(self, checked, changed):
        super().__init__()
        self.setCheckable(True)
        self.setChecked(checked)
        self.setCursor(Qt.PointingHandCursor)
        self.toggled.connect(changed)

    def sizeHint(self):
        return QSize(44, 26)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#30d158" if self.isChecked() else "#3a3a3c"))
        p.drawRoundedRect(QRectF(0, 0, 44, 26), 13, 13)
        p.setBrush(QColor("white"))
        p.drawEllipse(QRectF(21 if self.isChecked() else 3, 3, 20, 20))


class Settings(QDialog):
    def __init__(self, island):
        super().__init__()
        self.island = island
        self.setWindowTitle("IslandPC settings")
        self.setWindowFlag(Qt.WindowStaysOnTopHint)
        self.setStyleSheet(STYLE)
        self.resize(640, 520)
        layout = QHBoxLayout(self)
        menu, pages = QListWidget(), QStackedWidget()
        menu.setFixedWidth(150)
        layout.addWidget(menu)
        layout.addWidget(pages)
        for name in dict.fromkeys(option[0] for option in OPTIONS):
            menu.addItem(name)
            page = QWidget()
            column = QVBoxLayout(page)
            title = QLabel(name)
            title.setObjectName("title")
            column.addWidget(title)
            for _, key, label, choices in (o for o in OPTIONS if o[0] == name):
                column.addWidget(self.row(label, self.control(key, choices)))
            if name == "Behaviour":
                column.addWidget(self.row("Start with Windows", Toggle(autostart_enabled(), set_autostart)))
            column.addStretch()
            reset = QPushButton("Reset all settings")
            reset.clicked.connect(self.reset)
            column.addWidget(reset, alignment=Qt.AlignRight)
            pages.addWidget(page)
        menu.currentRowChanged.connect(pages.setCurrentIndex)
        menu.setCurrentRow(0)

    def row(self, label, control):
        card = QFrame()
        card.setObjectName("card")
        line = QHBoxLayout(card)
        line.setContentsMargins(14, 8, 14, 8)
        line.addWidget(QLabel(label))
        line.addStretch()
        line.addWidget(control)
        return card

    def control(self, key, choices):
        value = self.island.cfg[key]
        change = lambda new: self.island.apply(key, new)
        if choices is bool:
            return Toggle(value, change)
        if choices is str:
            field = QLineEdit(value)
            field.editingFinished.connect(lambda: change(field.text().strip() or value))
            return field
        if isinstance(choices, tuple):
            box = QWidget()
            line = QHBoxLayout(box)
            line.setContentsMargins(0, 0, 0, 0)
            slider, number = QSlider(Qt.Horizontal), QLabel(str(value))
            slider.setRange(*choices)
            slider.setValue(value)
            slider.setFixedWidth(180)
            number.setFixedWidth(40)
            slider.valueChanged.connect(lambda new: (number.setText(str(new)), change(new)))
            line.addWidget(slider)
            line.addWidget(number)
            return box
        combo = QComboBox()
        if choices == "screens":
            combo.addItems([f"Screen {i + 1}" for i in range(len(QApplication.screens()))])
            combo.setCurrentIndex(value)
            combo.currentIndexChanged.connect(change)
        else:
            combo.addItems(choices)
            combo.setCurrentText(value)
            combo.currentTextChanged.connect(change)
        return combo

    def reset(self):
        for key, value in DEFAULTS.items():
            self.island.apply(key, value)
        self.close()
        self.island.show_settings()
