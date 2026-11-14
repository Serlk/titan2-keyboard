"""Неблокирующее соединение по сокету с очередью отправки (подписчики и оболочка)."""

from gi.repository import GLib


class Conn:
    """Неблокирующий сокет со своей очередью отправки.

    Медленный читатель не останавливает клавиатуру: что не ушло сразу, допишется,
    когда сокет станет готов к записи. Переполнение очереди или ошибка — on_error(conn).
    """
    LIMIT = 1 << 20

    def __init__(self, sock, on_error):
        sock.setblocking(False)
        self.sock = sock
        self.on_error = on_error
        self.out = bytearray()
        self.inbuf = b""
        self.rwatch = None          # обработчик чтения (ставит владелец)
        self.wwatch = None
        self.closed = False

    def send(self, data):
        if self.closed:
            return False
        if not self.out:
            try:
                n = self.sock.send(data)
            except BlockingIOError:
                n = 0
            except OSError:
                self.on_error(self)
                return False
            data = data[n:]
            if not data:
                return True
        self.out += data
        if len(self.out) > self.LIMIT:
            self.on_error(self)
            return False
        if self.wwatch is None:
            self.wwatch = GLib.io_add_watch(self.sock.fileno(), GLib.IO_OUT | GLib.IO_ERR | GLib.IO_HUP,
                                            self._writable)
        return True

    def _writable(self, fd, cond):
        try:
            n = self.sock.send(self.out)
        except BlockingIOError:
            return True
        except OSError:
            self.wwatch = None          # обработчик снимется сам: возвращаем False
            self.on_error(self)
            return False
        del self.out[:n]
        if self.out:
            return True
        self.wwatch = None
        return False

    def close(self):
        if self.closed:
            return
        self.closed = True
        for w in (self.rwatch, self.wwatch):
            if w is not None:
                GLib.source_remove(w)
        self.rwatch = self.wwatch = None
        self.sock.close()
