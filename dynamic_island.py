"""IslandPC - a Dynamic Island for Windows.

Hover: open | Wheel: switch tab | Right-click: settings / quit
"""
import asyncio
import ctypes
import json
import math
import sys
import threading
import time
import urllib.parse
import urllib.request
from ctypes import wintypes
from datetime import datetime

import psutil
from PySide6.QtCore import QEasingCurve, QPointF, QRect, QRectF, QSettings, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QApplication, QMenu, QWidget)
from winrt.windows.media.control import (
    GlobalSystemMediaTransportControlsSessionManager as MediaManager)
from winrt.windows.storage.streams import Buffer, InputStreamOptions

from settings import Settings, load

ACCENTS = {"Green": "#30d158", "Blue": "#0a84ff", "Purple": "#bf5af2",
           "Pink": "#ff375f", "Orange": "#ff9f0a"}
BACKGROUNDS = {"Black": "#000000", "Graphite": "#1a1a1d", "Midnight": "#0b1026"}
FLARE = 12  # concave corners joining the notch to the screen edge
WHITE, GREY = QColor("white"), QColor("#8e8e93")
GREEN, ORANGE, CARD = QColor("#30d158"), QColor("#ff9f0a"), QColor("#1c1c1e")


class Media(threading.Thread):
    """Reads the current Windows media session in the background."""

    def __init__(self):
        super().__init__(daemon=True)
        self.title = self.artist = ""
        self.art = b""
        self.playing = self.spotify = False
        self.progress = 0.0
        self.command = None

    def run(self):
        asyncio.run(self.loop())

    async def loop(self):
        manager = await MediaManager.request_async()
        while True:
            try:
                await self.poll(manager.get_current_session())
            except OSError:
                pass  # the player closed while we were reading it
            await asyncio.sleep(0.3)

    async def poll(self, session):
        if not session:
            self.title, self.art, self.playing = "", b"", False
            return
        self.spotify = "spotify" in session.source_app_user_model_id.lower()
        command, self.command = self.command, None
        if command == "prev":
            await session.try_skip_previous_async()
        elif command == "next":
            await session.try_skip_next_async()
        elif command == "play":
            await session.try_toggle_play_pause_async()
        info = await session.try_get_media_properties_async()
        self.playing = session.get_playback_info().playback_status == 4
        line = session.get_timeline_properties()
        total = line.end_time.total_seconds()
        self.progress = min(line.position.total_seconds() / total, 1) if total else 0
        art = b""
        if info.thumbnail:
            stream = await info.thumbnail.open_read_async()
            buffer = Buffer(stream.size)
            await stream.read_async(buffer, buffer.capacity, InputStreamOptions.READ_AHEAD)
            art = bytes(buffer)
        self.title, self.artist, self.art = info.title, info.artist, art


class Island(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.media = Media()
        self.media.start()
        self.weather = "Loading..."
        self.open, self.tab, self.zones = False, 0, {}
        self.alert, self.alert_end = "", 0
        self.last_title, self.plugged = "", self.power()
        self.prefs = QSettings("IslandPC", "IslandPC")
        self.cfg = load(self.prefs)
        self.refresh = threading.Event()
        threading.Thread(target=self.fetch_weather, daemon=True).start()
        self.close_at = 0
        self.dialog = None
        self.size_now = (self.cfg["width"], 32)

        self.anim = QVariantAnimation(self)
        self.anim.valueChanged.connect(self.setGeometry)
        self.setGeometry(self.target(self.size_now))
        self.clock = QTimer(self)
        self.clock.timeout.connect(self.tick)
        self.clock.start(80)

    def fetch_weather(self):
        while True:
            self.refresh.clear()
            city, unit, delay = self.cfg["city"], self.cfg["unit"], 900
            try:
                place = self.get_json("https://geocoding-api.open-meteo.com/v1/search?count=1&name="
                                      + urllib.parse.quote(city))["results"][0]
                data = self.get_json(
                    f"https://api.open-meteo.com/v1/forecast?latitude={place['latitude']}"
                    f"&longitude={place['longitude']}&current=temperature_2m,wind_speed_10m"
                    "&daily=temperature_2m_max,temperature_2m_min,precipitation_probability_max"
                    "&timezone=auto"
                    + ("&temperature_unit=fahrenheit" if unit == "°F" else ""))
                now, day = data["current"], data["daily"]
                self.weather = (
                    f"{place['name']}  {now['temperature_2m']:.0f}{unit}\n"
                    f"High {day['temperature_2m_max'][0]:.0f}°  "
                    f"Low {day['temperature_2m_min'][0]:.0f}°\n"
                    f"Rain {day['precipitation_probability_max'][0]}%  "
                    f"Wind {now['wind_speed_10m']:.0f} km/h")
            except (OSError, ValueError, KeyError, IndexError):
                self.weather, delay = "Weather unavailable", 60
            self.refresh.wait(delay)

    def get_json(self, url):
        with urllib.request.urlopen(url, timeout=10) as reply:
            return json.load(reply)

    def tabs(self):
        return ["Music"] + [n for n in ("Weather", "System") if self.cfg[n.lower()]]

    def now(self):
        return datetime.now().strftime("%H:%M" if self.cfg["clock24"] else "%I:%M %p")

    def show_settings(self):
        self.dialog = Settings(self)
        self.dialog.show()

    def power(self):
        battery = psutil.sensors_battery()
        return battery.power_plugged if battery else None

    def apply(self, name, value):
        self.cfg[name] = value
        self.prefs.setValue(name, value)
        self.tab = 0
        self.size_now = None  # forces a resize on the next tick
        if name in ("city", "unit"):
            self.refresh.set()

    def target(self, size):
        screens = QApplication.screens()
        screen = screens[min(self.cfg["screen"], len(screens) - 1)].geometry()
        k = self.cfg["scale"] / 100
        width, height = round(size[0] * k), round(size[1] * k)
        top = screen.top() + (8 if self.cfg["shape"] == "Pill" else 0)
        x = screen.center().x() - width // 2 + self.cfg["offset"]
        return QRect(x, top, width, height)

    def fullscreen(self):
        user = ctypes.windll.user32
        window = user.GetForegroundWindow()
        name = ctypes.create_unicode_buffer(64)
        user.GetClassNameW(window, name, 64)
        if not window or name.value in ("Progman", "WorkerW"):
            return False
        rect = wintypes.RECT()
        user.GetWindowRect(window, ctypes.byref(rect))
        return (rect.left <= 0 and rect.top <= 0
                and rect.right >= user.GetSystemMetrics(0)
                and rect.bottom >= user.GetSystemMetrics(1))

    def notify(self, text):
        self.alert, self.alert_end = text, time.time() + self.cfg["alert_time"]

    def tick(self):
        if self.power() != self.plugged:
            self.plugged = self.power()
            if self.cfg["power_alerts"]:
                self.notify("⚡ Charging" if self.plugged else "🔋 On battery")
        if self.media.title and self.media.title != self.last_title:
            self.last_title = self.media.title
            if self.cfg["track_alerts"]:
                self.notify(f"♪ {self.last_title}")
        if time.time() >= self.alert_end:
            self.alert = ""
        size = (500, 184) if self.open else (380, 44) if self.alert else (self.cfg["width"], 32)
        if size != self.size_now:
            self.size_now = size
            self.anim.stop()
            self.anim.setDuration(self.cfg["duration"])
            curve = QEasingCurve(QEasingCurve.OutBack if self.cfg["bounce"] else QEasingCurve.OutCubic)
            curve.setOvershoot(1.1)
            self.anim.setEasingCurve(curve)
            self.anim.setStartValue(self.geometry())
            self.anim.setEndValue(self.target(size))
            self.anim.start()
        if self.close_at and time.time() >= self.close_at:
            self.open, self.close_at = False, 0
        self.setWindowOpacity(self.cfg["opacity"] / 100)
        self.setVisible(not (self.cfg["fullscreen"] and self.fullscreen()))
        self.update()

    def text(self, p, rect, value, size=11, color=WHITE, align=Qt.AlignCenter):
        p.setFont(QFont("Segoe UI", size, QFont.DemiBold))
        p.setPen(color)
        p.drawText(rect, align, p.fontMetrics().elidedText(value, Qt.ElideRight, rect.width()))

    def box(self, p, rect, color, radius):
        p.setPen(Qt.NoPen)
        p.setBrush(color)
        p.drawRoundedRect(rect, radius, radius)

    def view(self):
        k = self.cfg["scale"] / 100
        return self.width() / k, self.height() / k

    def notch(self, p):
        w, h, f = self.view()[0], self.view()[1], FLARE
        r = min(h / 2, self.cfg["radius"])
        if self.cfg["shape"] == "Pill":
            return self.box(p, QRectF(0, 0, w, h), QColor(BACKGROUNDS[self.cfg["background"]]), r)
        path = QPainterPath()
        path.moveTo(0, 0)
        path.quadTo(f, 0, f, f)
        path.lineTo(f, h - r)
        path.quadTo(f, h, f + r, h)
        path.lineTo(w - f - r, h)
        path.quadTo(w - f, h, w - f, h - r)
        path.lineTo(w - f, f)
        path.quadTo(w - f, 0, w, 0)
        path.closeSubpath()
        p.fillPath(path, QColor(BACKGROUNDS[self.cfg["background"]]))

    def cover(self, p, rect, radius):
        image = QImage.fromData(self.media.art)
        self.box(p, rect, CARD, radius)
        if image.isNull():
            return QColor(ACCENTS.get(self.cfg["accent"], "#30d158"))
        if self.media.spotify:  # cut off the Spotify logo and side margins
            w, h = image.width(), image.height()
            image = image.copy(w * 33 // 300, 0, w * 234 // 300, h * 234 // 300)
        path = QPainterPath()
        path.addRoundedRect(QRectF(rect), radius, radius)
        p.save()
        p.setClipPath(path)
        p.drawImage(rect, image)
        p.restore()
        # average colour of the artwork, brightened so it shows on black
        average = image.scaled(1, 1, Qt.IgnoreAspectRatio, Qt.SmoothTransformation).pixelColor(0, 0)
        if self.cfg["accent"] != "Auto":
            return QColor(ACCENTS[self.cfg["accent"]])
        return QColor.fromHsv(max(average.hsvHue(), 0), average.hsvSaturation(), 240)

    def bars(self, p, right, middle, color):
        if not self.cfg["bars"]:
            return
        for i in range(5):
            height = 3 + 11 * abs(math.sin(time.time() * 5 + i * 1.3)) if self.media.playing else 3
            self.box(p, QRectF(right - 27 + i * 6, middle - height / 2, 3, height), color, 1.5)

    def button(self, p, key, x, y):
        self.zones[key] = QRect(x - 20, y - 18, 40, 36)
        p.setPen(Qt.NoPen)
        p.setBrush(WHITE)

        def triangle(left, width):
            path = QPainterPath()
            path.moveTo(left, y - 8)
            path.lineTo(left + width, y)
            path.lineTo(left, y + 8)
            p.drawPath(path)

        if key == "next":
            triangle(x - 12, 12)
            triangle(x, 12)
        elif key == "prev":
            triangle(x + 12, -12)
            triangle(x, -12)
        elif self.media.playing:
            self.box(p, QRectF(x - 7, y - 9, 5, 18), WHITE, 2)
            self.box(p, QRectF(x + 2, y - 9, 5, 18), WHITE, 2)
        else:
            triangle(x - 6, 15)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        p.scale(self.cfg["scale"] / 100, self.cfg["scale"] / 100)
        self.notch(p)
        self.zones = {}
        inner = QRect(28, 0, round(self.view()[0]) - 56, round(self.view()[1]))
        left = Qt.AlignLeft | Qt.AlignVCenter
        right = Qt.AlignRight | Qt.AlignVCenter
        if self.open and self.view()[1] > 150:
            self.paint_open(p)
        elif self.alert:
            self.text(p, inner, self.alert)
        elif self.media.title:
            color = self.cover(p, QRect(22, 5, 22, 22), 6)
            self.bars(p, self.view()[0] - 22, self.view()[1] / 2, color)
        else:
            battery = psutil.sensors_battery()
            self.text(p, inner, self.now(), 10, align=left)
            self.text(p, inner, f"{battery.percent:.0f}%" if battery else "", 10, GREEN, right)

    def gear(self, p, x, y):
        self.zones["settings"] = QRect(x - 14, y - 14, 28, 28)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(GREY, 3, Qt.SolidLine, Qt.RoundCap))
        for i in range(8):
            dx, dy = math.cos(i * math.pi / 4), math.sin(i * math.pi / 4)
            p.drawLine(QPointF(x + dx * 6, y + dy * 6), QPointF(x + dx * 8, y + dy * 8))
        p.setPen(QPen(GREY, 2.5))
        p.drawEllipse(QPointF(x, y), 5, 5)

    def paint_open(self, p):
        self.gear(p, 458, 20)
        for i, name in enumerate(self.tabs()):
            zone = QRect(26 + i * 78, 8, 74, 24)
            if i == self.tab:
                self.box(p, zone, CARD, 12)
            self.text(p, zone, name, 9, WHITE if i == self.tab else GREY)
            self.zones[i] = zone
        self.text(p, QRect(324, 8, 110, 24), self.now(), 10,
                  align=Qt.AlignRight | Qt.AlignVCenter)
        left = Qt.AlignLeft | Qt.AlignVCenter
        tab = self.tabs()[self.tab]
        if tab == "Music":
            if not self.media.title:
                return self.text(p, QRect(0, 40, 500, 130), "Nothing playing", color=GREY)
            color = self.cover(p, QRect(30, 46, 118, 118), 20)
            self.text(p, QRect(168, 50, 260, 26), self.media.title, 13, align=left)
            self.text(p, QRect(168, 76, 260, 20), self.media.artist, 10, GREY, left)
            self.bars(p, 470, 63, color)
            self.box(p, QRectF(168, 108, 302, 5), CARD, 2.5)
            self.box(p, QRectF(168, 108, 302 * self.media.progress, 5), color, 2.5)
            for x, key in ((259, "prev"), (319, "play"), (379, "next")):
                self.button(p, key, x, 145)
        elif tab == "Weather":
            lines = self.weather.split("\n")
            if len(lines) < 3:
                return self.text(p, QRect(0, 40, 500, 130), self.weather, color=GREY)
            city, temperature = lines[0].rsplit("  ", 1)
            self.text(p, QRect(36, 52, 200, 70), temperature, 36, align=left)
            self.text(p, QRect(36, 126, 200, 24), city, 11, GREY, left)
            for i, line in enumerate(lines[1:]):
                card = QRect(250, 58 + i * 50, 220, 40)
                self.box(p, card, CARD, 14)
                self.text(p, card, line, 10)
        else:
            gauges = (("CPU", psutil.cpu_percent(), QColor("#0a84ff")),
                      ("RAM", psutil.virtual_memory().percent, QColor("#bf5af2")),
                      ("Disk", psutil.disk_usage("C:\\").percent, ORANGE))
            for i, (name, value, color) in enumerate(gauges):
                ring = QRect(72 + i * 142, 46, 72, 72)
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(CARD, 8))
                p.drawEllipse(ring)
                p.setPen(QPen(color, 8, Qt.SolidLine, Qt.RoundCap))
                p.drawArc(ring, 90 * 16, int(-value * 3.6 * 16))
                self.text(p, ring, f"{value:.0f}%", 11)
                self.text(p, QRect(ring.x(), 132, 72, 22), name, 10, GREY)

    def enterEvent(self, _):
        self.close_at = 0
        if self.cfg["open_on"] == "Hover":
            self.open = True

    def leaveEvent(self, _):
        self.close_at = time.time() + self.cfg["delay"] / 1000

    def mousePressEvent(self, event):
        if event.button() == Qt.RightButton:
            menu = QMenu(self)
            settings = menu.addAction("Settings")
            leave = menu.addAction("Quit")
            chosen = menu.exec(event.globalPosition().toPoint())
            if chosen == settings:
                self.show_settings()
            elif chosen == leave:
                QApplication.quit()
            return
        if not self.open:
            self.open = True
            return
        point = event.position().toPoint() * (100 / self.cfg["scale"])
        for key, zone in self.zones.items():
            if zone.contains(point):
                if key == "settings":
                    self.open = False
                    self.show_settings()
                elif isinstance(key, int):
                    self.tab = key
                else:
                    self.media.command = key

    def wheelEvent(self, event):
        step = 1 if event.angleDelta().y() > 0 else -1
        self.tab = (self.tab - step) % len(self.tabs())


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)  # closing settings must not quit
    island = Island()
    island.show()
    sys.exit(app.exec())
