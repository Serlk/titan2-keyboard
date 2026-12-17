"""Перебор в Chromium с настоящим Engine и без чтения физических устройств."""
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, call

from titan_keyboard.engine import Engine

try:
    from titan_keyboard.daemon import Daemon
except ModuleNotFoundError as e:
    if e.name not in ("evdev", "gi", "cairo", "pywayland"):
        raise
    Daemon = None


def keyboard(ime):
    d = Daemon.__new__(Daemon)
    d.titan = True
    d.control = {}
    d.keymap = {50: "M", 30: "A", 14: "BKSP", 28: "ENTER", 42: "SHIFT"}
    d.mouse = d.ctrl = False
    d.pending_tap = d.last_commit = d.paste_pending = d.sym_hold = None
    d._leave_timer = None
    d.swallowed, d.raw_down = set(), set()
    d.app_id = "chromium-browser"
    d.ime = ime
    d.engine = Engine(layouts=["russian_standard"])
    d.corrector = Mock(last=None)
    d.clipboard = Mock()
    d.clipboard.expire.return_value = False
    for name in ("_start_typing", "_maybe_autocap", "_state_changed", "publish", "_emit",
                 "_schedule", "_refresh_items", "_symview", "_bar", "_shell", "_update_terminal"):
        setattr(d, name, Mock())
    return d


@unittest.skipIf(Daemon is None, "нужны зависимости демона Titan")
class TestChromium(unittest.TestCase):
    def setUp(self):
        self.ime = Mock(state=SimpleNamespace(active=True, private=False, text="", cursor=0, anchor=0),
                        available=True, activations=1)
        self.d = keyboard(self.ime)

    def tap(self, at, code=50):
        self.d._key(code, 1, at)
        self.d._key(code, 0, at + .03)

    def expire(self, at):
        self.d._now = lambda: at
        self.d._on_timer()
        if self.d.pending_tap and self.d.pending_tap.check_until is not None:
            self.d._now = lambda: at + .06
            self.d._on_timer()

    def test_browser_already_confirmed_on_click(self):
        state = self.ime.state
        state.text = "тест"
        state.cursor = state.anchor = len(state.text.encode())
        self.tap(1)
        self.tap(1.15)
        self.d._now = lambda: 1.65
        self.d._on_timer()
        self.d._field_info = Mock(return_value={})
        state.text += "б"
        state.cursor = state.anchor = 0
        self.d._field(state)
        self.expire(2)
        self.ime.commit_string.assert_not_called()
        self.ime.preedit.assert_called_with("")

    def test_taps(self):
        for i in range(3):
            self.tap(1 + .15*i)
        self.assertEqual([x.args[0] for x in self.ime.preedit.call_args_list], ["ь", "б", "ю"])
        self.expire(1.48)
        self.ime.commit_string.assert_not_called()
        self.expire(2)
        self.expire(3)
        self.ime.commit_string.assert_called_once_with("ю")
        self.ime.delete_before.assert_not_called()
        self.d._maybe_autocap.assert_called_once()

    def test_other_key_finishes_first(self):
        self.tap(1)
        self.tap(1.2)
        self.tap(1.3, 30)
        self.expire(2)
        self.assertEqual([x.args[0] for x in self.ime.commit_string.call_args_list], ["б", "ф"])

    def test_separate_letters(self):
        self.tap(1)
        self.tap(1.6)
        self.expire(3)
        self.assertEqual([x.args[0] for x in self.ime.commit_string.call_args_list], ["ь", "ь"])

    def test_backspace_does_not_remove_previous_character(self):
        self.tap(1)
        self.tap(1.2, 14)
        self.expire(2)
        self.ime.preedit.assert_called_with("")
        self.ime.commit_string.assert_not_called()
        self.ime.delete_before.assert_not_called()
        self.d._emit.assert_not_called()
        self.assertFalse(self.d.swallowed)

    def test_retract(self):
        self.tap(1)
        self.d._retract("M")
        self.expire(2)
        self.ime.preedit.assert_called_with("")
        self.ime.commit_string.assert_not_called()

    def test_backspace_repeat_after_undoing_preedit(self):
        self.tap(1)
        for value in (1, 2, 2, 0):
            self.d._key(14, value, 1.2)
        self.assertEqual(self.d._emit.call_args_list, [call(14, 1), call(14, 2), call(14, 0)])
        self.assertFalse(self.d.swallowed or self.d.raw_down)

    def test_backspace_after_timeout_with_delayed_timer(self):
        self.tap(1)
        self.tap(1.6, 14)
        self.ime.commit_string.assert_called_once_with("ь")
        self.assertEqual(self.d._emit.call_args_list, [call(14, 1), call(14, 0)])

    def test_new_field_does_not_receive_pending_letter(self):
        self.tap(1)
        self.ime.activations += 1
        self.d._field_info = Mock(return_value={})
        self.d._field(self.ime.state)
        self.expire(2)
        self.ime.commit_string.assert_not_called()
        self.ime.preedit.assert_called_once_with("ь")
        self.tap(2.1)
        self.expire(3)
        self.ime.commit_string.assert_called_once_with("ь")

    def test_shift_and_hold(self):
        self.d.engine.long_press = "shift"
        self.d._key(50, 1, 1)
        self.expire(1.31)
        self.d._key(50, 0, 1.4)
        self.expire(2)
        self.ime.commit_string.assert_called_once_with("Ь")
        self.ime.delete_before.assert_not_called()

    def test_rolling_keys_only_change_last_letter(self):
        self.d._key(30, 1, 1)
        self.tap(1.1)
        self.expire(1.31)
        self.d._key(30, 0, 1.4)
        self.expire(1.6)
        self.d._key(50, 1, 2)
        self.tap(2.1, 30)
        self.expire(2.32)
        self.d._key(50, 0, 2.4)
        self.ime.delete_before.assert_not_called()
        self.assertEqual([x.args[0] for x in self.ime.commit_string.call_args_list], ["ф", "ь", "ь", "ф"])

    def test_other_apps_and_private_fields(self):
        for app, private in (("org.telegram.desktop", False), ("chromium", True)):
            self.ime.reset_mock()
            self.d = keyboard(self.ime)
            self.d.app_id, self.ime.state.private = app, private
            self.tap(1)
            self.tap(1.15)
            self.ime.preedit.assert_not_called()
            self.ime.delete_before.assert_called_once_with(1)
            self.ime.commit_string.assert_called_with("б")
