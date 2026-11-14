"""Таймеры по требованию, отложенная запись обучения, неблокирующая отправка."""

import json
import os
import socket
import tempfile
import unittest

from titan_keyboard.clipboard import History
from titan_keyboard.engine import Commit, Delete, Engine
from titan_keyboard.words import Learned

try:
    from gi.repository import GLib

    from titan_keyboard.conn import Conn
except ImportError:          # без PyGObject Conn не проверить
    Conn = None


class TestEngineDeadline(unittest.TestCase):
    def test_long_press_deadline(self):
        e = Engine()
        self.assertIsNone(e.next_deadline())
        e.key_down("Q", 10.0)
        self.assertAlmostEqual(e.next_deadline(), 10.0 + e.long_press_s)
        self.assertEqual(e.tick(10.1), [])
        out = e.tick(10.0 + e.long_press_s)
        self.assertTrue(any(isinstance(a, Delete) for a in out) and any(isinstance(a, Commit) for a in out))
        self.assertIsNone(e.next_deadline())          # сработало — ждать больше нечего
        e.key_up("Q", 11.0)
        self.assertIsNone(e.next_deadline())

    def test_no_deadline_when_long_press_off_or_released(self):
        e = Engine()
        e.long_press = "off"
        e.key_down("Q", 1.0)
        self.assertIsNone(e.next_deadline())
        e.long_press = "alt"
        e.key_up("Q", 1.05)
        self.assertIsNone(e.next_deadline())

    def test_terminal_space_deadline(self):
        e = Engine()
        e.terminal = True
        e.key_down("SPACE", 5.0)
        self.assertAlmostEqual(e.next_deadline(), 5.0 + e.long_press_s)
        e.tick(5.0 + e.long_press_s)
        self.assertIsNone(e.next_deadline())


class TestClipboardExpiry(unittest.TestCase):
    def test_next_expiry(self):
        now = [1000.0]
        h = History(clock=lambda: now[0], private_s=60)
        self.assertIsNone(h.next_expiry())
        h.add("обычное")
        self.assertIsNone(h.next_expiry())             # без max_age обычное не истекает
        h.add("пароль", private=True)
        self.assertEqual(h.next_expiry(), 1060.0)
        h.max_age_s = 30
        self.assertEqual(h.next_expiry(), 1030.0)
        now[0] = 1061.0
        self.assertTrue(h.expire())
        self.assertIsNone(h.next_expiry())


class TestLearnedDeferred(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "learned.json")
        self.dirty = 0

    def tearDown(self):
        self.tmp.cleanup()

    def on_dirty(self):
        self.dirty += 1

    def disk(self):
        with open(self.path, encoding="utf-8") as f:
            return json.load(f)

    def test_writes_only_on_flush(self):
        lr = Learned(self.path, on_dirty=self.on_dirty)
        lr.learn("титан", "клавиатура")
        lr.learn("титан")
        self.assertEqual(self.dirty, 2)
        self.assertFalse(os.path.exists(self.path))
        lr.flush()
        self.assertEqual(self.disk()["words"], {"титан": 2})
        mtime = os.stat(self.path).st_mtime_ns
        lr.flush()                                     # нечего писать — файл не трогаем
        self.assertEqual(os.stat(self.path).st_mtime_ns, mtime)

    def test_reload_keeps_pending_and_respects_forget(self):
        lr = Learned(self.path, on_dirty=self.on_dirty)
        lr.learn("старое")
        lr.learn("забудь")
        lr.flush()
        lr.learn("новое")                              # ещё не записано
        lr.learn("забудь")                             # тоже не записано
        # программа настроек забыла слово и попросила перечитать
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump({"words": {"старое": 1}, "bigrams": {}}, f)
        lr.reload()
        self.assertEqual(lr.words, {"старое": 1, "новое": 1})
        self.assertEqual(list(lr.with_prefix("заб")), [])
        lr.flush()
        self.assertEqual(self.disk()["words"], {"старое": 1, "новое": 1})

    def test_prefix_index(self):
        lr = Learned(self.path)
        for w in ("Ёлка", "ёжик", "yes"):
            lr.learn(w)
        self.assertEqual(sorted(lr.with_prefix("е")), ["Ёлка", "ёжик"])
        lr.forget("ёжик")
        self.assertEqual(list(lr.with_prefix("е")), ["Ёлка"])
        self.assertEqual(Learned(self.path).words, {"Ёлка": 1, "yes": 1})


@unittest.skipIf(Conn is None, "нужен PyGObject")
class TestConn(unittest.TestCase):
    def pump(self):
        ctx = GLib.MainContext.default()
        while ctx.pending():
            ctx.iteration(False)

    def test_slow_reader_does_not_block(self):
        a, b = socket.socketpair()
        errors = []
        c = Conn(a, errors.append)
        chunk = b"x" * 65536
        for _ in range(8):                             # больше, чем вмещает буфер сокета
            self.assertTrue(c.send(chunk))
        self.assertTrue(c.out)                         # остаток ждёт в очереди, send не заблокировался
        got = bytearray()
        b.setblocking(False)
        while len(got) < 8 * 65536:
            self.pump()
            try:
                got += b.recv(1 << 20)
            except BlockingIOError:
                pass
        self.assertEqual(bytes(got), chunk * 8)
        self.assertFalse(c.out)
        self.assertEqual(errors, [])
        c.close()
        b.close()

    def test_overflow_and_peer_gone(self):
        a, b = socket.socketpair()
        errors = []
        c = Conn(a, errors.append)
        while not errors:
            c.send(b"y" * 65536)                       # читатель молчит — очередь переполняется
        self.assertIs(errors[0], c)
        c.close()
        b.close()
        a2, b2 = socket.socketpair()
        errors2 = []
        c2 = Conn(a2, errors2.append)
        b2.close()
        self.assertFalse(c2.send(b"z"))                # EPIPE — не исключение, а on_error
        self.assertEqual(errors2, [c2])
        c2.close()


if __name__ == "__main__":
    unittest.main()
