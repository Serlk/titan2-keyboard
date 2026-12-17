"""Цвета полос клавиатуры из темы окружения, со сменой темы на лету.

Источник темы:
- Field/Signal (в его сессии задан FIELD_SIGNAL_CONTROL) — палитра и шрифт оболочки
  по её сокету управления (команда watch-appearance), углы прямые, как рамки оболочки;
- titan-theme, если установлен;
- иначе встроенные тёмные цвета.
Полосы подписываются через follow(redraw) и перерисовываются сами.
"""

import json
import os
import socket
from types import SimpleNamespace

try:
    import titan_theme
    from titan_theme import effects as titan_effects
except ImportError:
    titan_theme = titan_effects = None

C = SimpleNamespace(
    panel=(0.06, 0.065, 0.08), key=(0.14, 0.153, 0.184), text=(0.925, 0.933, 0.95),
    muted=(0.55, 0.57, 0.62), accent=(100 / 255, 150 / 255, 1.0), line=(1, 1, 1),
    font="DejaVu Sans", dark=True,
    # «стекло»: niri размывает фон полос (titan_theme/effects.py) — тогда фон полупрозрачный
    blur=False, glass=1.0,
    rounding=1.0,        # множитель скруглений: 0 — прямые углы (Field/Signal)
    warn=(0.94, 0.70, 0.24))

FIELD_SIGNAL = os.environ.get("FIELD_SIGNAL_CONTROL")
_listeners = []


def _notify():
    for redraw in _listeners:
        redraw()


def _apply(t):
    # панель полос — между фоном и поверхностью темы, как раньше у тёмной
    C.panel = tuple(b + (s - b) * 0.4 for b, s in zip(t.bg, t.surface))
    C.key, C.text, C.muted, C.accent = t.surface2, t.text, t.muted, t.accent
    C.line = (1, 1, 1) if t.dark else (0, 0, 0)
    C.font, C.dark = t.font, t.dark
    C.blur = bool(getattr(t, "effects", False)) and titan_effects is not None and titan_effects.supported()
    C.glass = titan_theme.surface_alpha(t) if C.blur else 1.0
    _notify()


def _hex(value, default):
    try:
        v = value.lstrip("#")
        return tuple(int(v[i:i + 2], 16) / 255 for i in (0, 2, 4)) if len(v) == 6 else default
    except (AttributeError, ValueError):
        return default


def apply_field_signal(msg):
    """Сообщение watch-appearance оболочки Field/Signal: {"theme": {...}, "style": ..., "language": ...}."""
    t = msg.get("theme") if isinstance(msg, dict) else None
    if not isinstance(t, dict):
        return
    C.panel = _hex(t.get("bg"), C.panel)          # полосы — как панель оболочки
    C.key = _hex(t.get("surface"), C.key)
    C.text = _hex(t.get("ink"), C.text)
    C.muted = _hex(t.get("muted"), C.muted)
    C.accent = _hex(t.get("accent"), C.accent)
    C.warn = _hex(t.get("danger"), C.warn)
    C.line = C.text                               # блики и разделители — цветом текста, как в теме
    C.dark = sum(C.panel) / 3 < 0.5
    C.font = "DejaVu Sans Mono" if msg.get("style") == "raster" else "DejaVu Sans"
    C.blur, C.glass, C.rounding = False, 1.0, 0.0
    _notify()


def _watch_field_signal(path):
    """Подписка на тему оболочки; оболочка перезапустилась — переподключение с паузой до 30 с."""
    from gi.repository import GLib
    st = {"sock": None, "buf": b"", "delay": 1}

    def retry():
        GLib.timeout_add_seconds(st["delay"], connect)
        st["delay"] = min(30, st["delay"] * 2)

    def connect():
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            sock.connect(path)
            sock.sendall(b'{"command": "watch-appearance"}\n')
            sock.setblocking(False)
        except OSError:
            sock.close()
            retry()
            return False
        st.update(sock=sock, buf=b"", delay=1)
        GLib.io_add_watch(sock.fileno(), GLib.IO_IN | GLib.IO_HUP | GLib.IO_ERR, readable)
        return False

    def readable(fd, cond):
        try:
            data = st["sock"].recv(65536)
        except BlockingIOError:
            return True
        except OSError:
            data = b""
        if not data:
            st["sock"].close()
            st["sock"] = None
            retry()
            return False
        *lines, st["buf"] = (st["buf"] + data).split(b"\n")
        for line in lines:
            try:
                apply_field_signal(json.loads(line))
            except ValueError:
                continue
        return True

    connect()


def gtk_colors():
    """Цвета для CSS окон GTK (панель буфера): surface, text, muted, accent, warn — «#rrggbb»."""
    def h(c):
        return "#" + "".join(f"{round(x * 255):02x}" for x in c)
    return {"surface": h(C.key if C.rounding == 0 else C.panel), "text": h(C.text), "muted": h(C.muted),
            "accent": h(C.accent), "warn": h(C.warn)}


def follow(redraw):
    """Перерисовывать при смене темы (первая подписка запускает слежение)."""
    if titan_theme and not FIELD_SIGNAL and not _listeners:
        titan_theme.watch(_apply)
    _listeners.append(redraw)


if FIELD_SIGNAL:
    _watch_field_signal(FIELD_SIGNAL)
elif titan_theme:
    _apply(titan_theme.load())
