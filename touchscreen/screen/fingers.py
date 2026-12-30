"""Two fingers on the bed mesh. The screen program itself sees only one finger.
This reads the touch panel beside it, never locks it and changes nothing, so all other touches work as before.
A page asks GET /<number of the last answer>. The answer comes when two fingers move or leave, or after 2 seconds:
    <number> <x> <y> <x> <y>    in points of the panel, or only the number without two fingers.
The panel is open only while a page asks. It ends with the screen program."""
import glob, os, select, socket, struct, sys, time

PORT = int(os.environ.get('M1D_FINGERS_PORT', '47913'))
EVENT = struct.Struct('llHHi')
REST = 0.03             # not more than about 30 answers in a second
X, Y, WHO = 0x35, 0x36, 0x39


def device():
    if os.environ.get('M1D_FINGERS_DEVICE'):
        return os.environ['M1D_FINGERS_DEVICE']
    for path in sorted(glob.glob('/sys/class/input/event*'), key=lambda p: int(p.rsplit('event', 1)[1])):
        with open(path + '/device/capabilities/abs') as f:
            words = f.read().split()
        bits = 0
        for word in words:
            bits = bits << 64 | int(word, 16)
        if bits >> X & 1 and bits >> Y & 1:
            return '/dev/input/' + os.path.basename(path)
    return None


class Panel:
    def __init__(self):
        self.fd = None
        self.count, self.said = 1, ''
        self.clear()

    def clear(self):
        self.one, self.frame, self.rest = {}, [], b''

    def open(self):
        if self.fd is None:
            try:
                self.fd = os.open(device() or '', os.O_RDONLY | os.O_NONBLOCK)
            except OSError:
                self.fd = None
            self.clear()

    def close(self):
        if self.fd is not None:
            os.close(self.fd)
        self.fd = None
        self.now('')

    def now(self, text):
        if text != self.said:
            self.said = text
            self.count += 1

    def read(self):
        try:
            data = os.read(self.fd, EVENT.size * 256)
        except BlockingIOError:
            return
        except OSError:
            data = b''
        if not data:
            return self.close()
        data = self.rest + data
        end = len(data) - len(data) % EVENT.size
        self.rest = data[end:]
        for _, _, kind, code, value in EVENT.iter_unpack(data[:end]):
            if kind == 3:
                self.one[code] = value
            elif kind == 0 and code == 2:           # the end of one finger
                if X in self.one and Y in self.one:
                    self.frame.append((self.one.get(WHO, len(self.frame)), self.one[X], self.one[Y]))
                self.one = {}
            elif kind == 0 and code == 0:           # the end of all fingers
                two = sorted(self.frame)[:2]
                self.now('%d %d %d %d' % (two[0][1:] + two[1][1:]) if len(two) == 2 else '')
                self.one, self.frame = {}, []
            elif kind == 0 and code == 3:           # some events were lost
                self.one, self.frame = {}, []


def main():
    parent = int(sys.argv[1]) if len(sys.argv) > 1 else os.getppid()       # the screen program
    door = socket.socket()
    door.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    for left in range(20, -1, -1):          # after a quick restart the old one can still be there for some seconds
        try:
            door.bind(('127.0.0.1', PORT))
            break
        except OSError:
            if not left:
                raise
            time.sleep(0.5)
    door.listen(4)
    door.setblocking(False)
    panel, asked, came = Panel(), {}, {}            # came: what a page has sent so far. asked: (last number, since when)
    last = used = 0.0

    def drop(c):
        asked.pop(c, None)
        came.pop(c, None)
        c.close()

    while os.getppid() == parent:
        now = time.monotonic()
        wait = 3.0
        for c, (seen, since) in list(asked.items()):
            new = panel.count != seen
            due = last + REST if new else since + 2
            if now >= due:
                text = ('%d %s' % (panel.count, panel.said)).strip().encode()
                del asked[c]
                try:
                    c.sendall(b'HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nCache-Control: no-store\r\nContent-Length: %d\r\n\r\n%s' % (len(text), text))
                except OSError:
                    drop(c)
                last = now
            else:
                wait = min(wait, due - now)
        if asked:
            used = now
        elif panel.fd is not None:
            if now - used > 1:
                panel.close()
            else:
                wait = min(wait, 1.1)
        ready = select.select([door] + list(came) + ([panel.fd] if panel.fd is not None else []), [], [], wait)[0]
        for r in ready:
            if r is door:
                try:
                    c = door.accept()[0]
                except OSError:
                    continue
                if len(came) >= 8:
                    c.close()
                    continue
                c.setblocking(False)
                c.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                came[c] = b''
            elif r == panel.fd:
                panel.read()
            elif r in came:
                try:
                    data = r.recv(2048)
                except BlockingIOError:
                    continue
                except OSError:
                    data = b''
                came[r] += data
                if not data or len(came[r]) > 4096:
                    drop(r)
                elif b'\r\n\r\n' in came[r]:
                    word = came[r].split(b' ', 2)[1:2]
                    came[r] = b''
                    number = word[0].strip(b'/') if word else b''
                    asked[r] = (int(number) if number.isdigit() else 0, time.monotonic())
                    panel.open()


if __name__ == '__main__':
    try:
        main()
    except OSError as e:
        sys.exit('fingers: %s' % e)
