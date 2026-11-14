"""Коды клавиш evdev → имена клавиш Titan для поддерживаемых устройств.

Имена: буквы A–Z, SPACE, ENTER, BKSP, SHIFT, ALT, SYM, FN, BACK (◁), HOME (□),
MENU (☰, только ноутбук). Чего нет в таблице — не клавиша Titan, её передают программам как есть.
"""

from evdev import ecodes as E

_LETTERS = {getattr(E, f"KEY_{c}"): c for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"}
_COMMON = {E.KEY_ENTER: "ENTER", E.KEY_BACKSPACE: "BKSP", E.KEY_SPACE: "SPACE"}

# Titan 2: драйвер aw9523-keypad, linux,keymap в mt6878-unihertz-titan2.dts (узел keyboard@58).
# Sym и Fn там KEY_PROG3 и KEY_PROG4: стоковые 253 и 251 libinput отбрасывает (DT до 27.10.2026
# и стоковое ядро шлют их — тоже понимаем, демон читает evdev напрямую). Alt — (8, 0), KEY_RIGHTALT.
# Верхний ряд по порядку: ⇧ sym ◁ □(KEY_APPSELECT) fn alt.
TITAN2 = {
    **_LETTERS, **_COMMON,
    E.KEY_LEFTSHIFT: "SHIFT",
    E.KEY_PROG3: "SYM", 253: "SYM",
    E.KEY_PROG4: "FN", 251: "FN",
    E.KEY_RIGHTALT: "ALT",
    E.KEY_BACK: "BACK",
    E.KEY_APPSELECT: "HOME",
}

# Ноутбук для разработки: функциональный ряд Titan на F1–F3 и `.
LAPTOP = {
    **_LETTERS, **_COMMON,
    E.KEY_LEFTSHIFT: "SHIFT", E.KEY_RIGHTSHIFT: "SHIFT",
    E.KEY_LEFTALT: "ALT",
    E.KEY_GRAVE: "SYM",
    E.KEY_F1: "BACK", E.KEY_F2: "HOME", E.KEY_F3: "MENU",
}

# Клавиши управления сессией (только ноутбук): не Titan, но и не программам.
LAPTOP_CONTROL = {E.KEY_F8: "TITAN_TOGGLE", E.KEY_F12: "POWER"}


def for_device(name):
    """Таблица и признак «устройство Titan» по имени устройства evdev."""
    if name == "TitanKey":
        return TITAN2, {}, True
    return LAPTOP, LAPTOP_CONTROL, False
