import unittest

from titan_keyboard.engine import Commit, Delete, Engine, Key, Keys


class TestEngine(unittest.TestCase):
    def setUp(self):
        self.e = Engine()
        self.t = 0.0

    def tap(self, key, gap=0.6):
        self.t += gap
        out = self.e.key_down(key, self.t)
        self.t += 0.05
        out += self.e.key_up(key, self.t)
        return out

    def text(self, keys, gap=0.6):
        out = []
        for k in keys:
            out += self.tap(k, gap)
        s = ""
        for a in out:
            if isinstance(a, Commit):
                s += a.text
            elif isinstance(a, Delete):
                s = s[:-a.chars]
        return s

    def test_lit_modifier_clears_outside_a_field(self):
        self.tap("SYM")
        self.tap("SYM")
        self.assertEqual(self.e.state()["sym"], 2)
        self.assertTrue(self.e.clear("SYM"))
        self.assertEqual(self.e.state()["sym"], 0)
        self.assertFalse(self.e.clear("SYM"))          # nothing lit: the key goes on to the gestures
        self.tap("ALT")
        self.tap("ALT", gap=0.1)                       # double tap: locked
        self.assertEqual(self.e.state()["alt"], "lock")
        self.assertFalse(self.e.clear("SHIFT"))
        self.assertTrue(self.e.clear("ALT"))
        self.assertEqual(self.e.state()["alt"], "off")
        self.assertFalse(self.e.clear("A"))

    def test_leaving_a_field_drops_one_shots_keeps_locks(self):
        self.tap("FN")
        self.tap("FN", gap=0.1)
        self.tap("SHIFT")
        self.assertTrue(self.e.leave_field())
        st = self.e.state()
        self.assertEqual((st["shift"], st["ctrl"]), ("off", "lock"))
        self.assertFalse(self.e.leave_field())
        self.tap("SYM")                                # the sym page is a mode of the field
        self.assertTrue(self.e.leave_field())
        self.assertEqual(self.e.state()["sym"], 0)

    def test_plain_letters(self):
        self.assertEqual(self.text("HELLO"), "hello")

    def test_shift_one_shot(self):
        self.assertEqual(self.text(["SHIFT", "H", "I"]), "Hi")

    def test_shift_double_tap_locks(self):
        self.tap("SHIFT")
        self.assertEqual(self.text(["SHIFT", "O", "K"], gap=0.2), "OK")
        self.assertEqual(self.e.shift.state, "lock")
        self.tap("SHIFT")
        self.assertEqual(self.text("A"), "a")

    def test_shift_hold(self):
        self.e.key_down("SHIFT", 1.0)
        out = self.e.key_down("A", 1.1) + self.e.key_down("B", 1.2)
        self.e.key_up("SHIFT", 1.3)
        self.assertEqual([a.text for a in out], ["A", "B"])
        self.assertEqual(self.e.shift.state, "off")

    def test_alt_layer_titan2(self):
        self.assertEqual(self.text(["ALT", "Q", "W"]), "0w")
        self.assertEqual(self.text(["ALT", "T"]), "(")

    def test_sym_pages(self):
        self.assertEqual(self.text(["SYM", "Q"]), "😀")          # страница эмодзи
        self.assertEqual(self.text(["SYM", "Q"]), "~")           # страница символов
        self.assertEqual(self.text(["SYM", "Q"]), "")            # страница буфера: буквы не печатают
        self.assertEqual(self.text(["SYM", "Q"]), "q")           # обычный ввод

    def test_layout_switch_and_multitap(self):
        self.e.key_down("SHIFT", 1.0)
        self.assertEqual(self.e.key_down("SPACE", 1.1), [])
        self.e.key_up("SHIFT", 1.2)
        self.assertEqual(self.e.layout, "russian_standard")
        self.assertEqual(self.text("GHBDTN"), "привет")
        self.assertEqual(self.text("TT", gap=0.2), "ё")           # е → ё мульти-тапом
        self.assertEqual(self.text(["SHIFT", "T", "T"], gap=0.2), "Ё")

    def test_fn_ctrl_layer(self):
        self.assertEqual(self.tap("FN") + self.tap("E"), [Keys("up")])
        self.assertEqual(self.tap("FN") + self.tap("C"), [Keys("ctrl+c")])
        self.assertEqual(self.tap("FN") + self.tap("W"), [Keys("shift+left")])
        self.assertEqual(self.tap("FN") + self.tap("G"), [Keys("ctrl+g")])     # в слое пусто
        self.assertEqual(self.text("A"), "a")                                     # одноразовый

    def test_sym_resets_modifiers(self):
        self.tap("FN"); self.tap("ALT")
        self.tap("SYM")
        st = self.e.state()
        self.assertEqual((st["ctrl"], st["alt"], st["sym"]), ("off", "off", 1))

    def _hold(self, key, secs):
        self.t += 0.6
        out = self.e.key_down(key, self.t)
        out += self.e.tick(self.t + secs)
        out += self.e.key_up(key, self.t + secs + 0.01)
        self.t += secs + 0.02
        return out

    def test_long_press_alt_replaces_letter(self):
        out = self._hold("Q", 0.4)                  # держу Q → 0 (alt-слой Titan 2)
        self.assertEqual(out, [Commit("q"), Delete(1), Commit("0")])
        self.assertEqual(self._hold("Q", 0.1), [Commit("q")])     # короткое — просто буква

    def test_long_press_modes(self):
        from titan_keyboard.config import Config
        e = Engine(cfg=Config(long_press="shift"))
        self.assertEqual(e.key_down("A", 1.0) + e.tick(1.5), [Commit("a"), Delete(1), Commit("A")])
        e = Engine(cfg=Config(long_press="variations"), variation_of=lambda ch: {"e": "è"}.get(ch))
        self.assertEqual(e.key_down("E", 1.0) + e.tick(1.5), [Commit("e"), Delete(1), Commit("è")])
        e = Engine(cfg=Config(long_press="off"))
        self.assertEqual(e.key_down("Q", 1.0) + e.tick(1.5), [Commit("q")])

    def test_config_layouts_and_timing(self):
        from titan_keyboard.config import Config
        e = Engine(cfg=Config(layouts=["russian_standard", "qwerty"], multitap_ms=200))
        self.assertEqual(e.layout, "russian_standard")
        self.assertEqual(e.multitap_s, 0.2)

    def test_terminal_fn_is_real_ctrl(self):
        self.e.terminal = True
        self.assertEqual(self.tap("FN") + self.tap("C"), [Keys("ctrl+c")])
        self.assertEqual(self.tap("FN") + self.tap("E"), [Keys("ctrl+e")])    # не стрелка
        self.e.terminal = False
        self.assertEqual(self.tap("FN") + self.tap("E"), [Keys("up")])

    def test_terminal_space_hold_is_tab(self):
        self.e.terminal = True
        self.assertEqual(self.tap("SPACE"), [Commit(" ")])                    # короткий — пробел
        self.assertEqual(self._hold("SPACE", 0.4), [Keys("tab")])             # долгий — Tab
        self.assertEqual(self._hold("Q", 0.4), [Commit("q")])                 # буквы без долгого

    def test_meta_from_extra_keys(self):
        self.e.meta.one_shot = True
        self.assertEqual(self.tap("B"), [Keys("alt+b")])
        self.assertEqual(self.text("B"), "b")

    def test_non_text_keys_pass_through(self):
        self.assertEqual(self.tap("ENTER"), [Key("ENTER")])
        self.assertEqual(self.tap("BKSP"), [Key("BKSP")])


if __name__ == "__main__":
    unittest.main()
