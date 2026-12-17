import unittest

from titan_keyboard import theme


class TestFieldSignalTheme(unittest.TestCase):
    def setUp(self):
        self.saved = dict(vars(theme.C))
        self.redraws = 0
        theme._listeners.append(self.redraw)

    def tearDown(self):
        theme._listeners.remove(self.redraw)
        vars(theme.C).update(self.saved)

    def redraw(self):
        self.redraws += 1

    def test_palette_font_and_corners(self):
        theme.apply_field_signal({"style": "raster", "language": "ru", "theme": {
            "bg": "#080c07", "surface": "#161e10", "ink": "#e1e9cd", "muted": "#a6b293",
            "accent": "#c1e77b", "line": "#53643a", "danger": "#f19c81"}})
        C = theme.C
        self.assertEqual(self.redraws, 1)
        self.assertAlmostEqual(C.accent[0], 0xc1 / 255)
        self.assertEqual(C.font, "DejaVu Sans Mono")
        self.assertEqual(C.rounding, 0.0)
        self.assertTrue(C.dark)
        self.assertEqual(theme.gtk_colors(), {"surface": "#161e10", "text": "#e1e9cd", "muted": "#a6b293",
                                              "accent": "#c1e77b", "warn": "#f19c81"})

    def test_bad_messages_are_ignored(self):
        before = dict(vars(theme.C))
        for msg in ({}, {"theme": "x"}, [], None, {"theme": {"bg": "zzz"}}):
            theme.apply_field_signal(msg)
        self.assertEqual(theme.C.panel, before["panel"])     # мусорный цвет — прежний


if __name__ == "__main__":
    unittest.main()
