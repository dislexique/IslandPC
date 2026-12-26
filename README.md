# IslandPC

A Dynamic Island for PC, inspired by the iPhone. Built with Python and PySide6.

## Installation

```bash
pip install -r requirements.txt
python dynamic_island.py
```

## Features

- **Idle:** a small pill showing the time and battery level
- **Hover:** expands to show CPU, RAM and media controls
- **Scroll wheel:** adds or removes one minute on the timer
- **Charger plugged or unplugged:** shows an alert
- **Right-click:** quits the app

## Compatibility

Designed mainly for Windows. On macOS, accessibility permission is required for media controls. On Linux with Wayland, window positioning and media keys may not work.
