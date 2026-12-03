"""Throwaway-room DeathLink probe (ADR-008, DL1 playtest): a tiny Archipelago client (stdlib only) that stands in for the second player.
It connects as a throwaway slot, prints every Bounce it receives, and sends a DeathLink on demand.

SAFETY (hard-coded, not options; QA M2): this is the only general AP client we ship that can send `Connect` and `Bounce`, so it refuses,
with exit code 2 and one line, before any socket is opened
  - any host other than exactly localhost, 127.0.0.1 or ::1 (URL parsed; ws:// wss:// or no scheme; user-info and lookalikes refused);
  - any slot name that does not start with `DLTest`,
and again checks the slot name the server reports in its Connected reply.

Usage: python -I ap_deathlink_probe.py <host[:port]|ws://host:port> <slot> [--no-tag] [--password PW] [--send-after SECONDS] [--listen SECONDS]
  stdin: `send` = send a DeathLink now, `quit` = leave.  --no-tag connects without the DeathLink tag (the option-off variant).
"""
import base64, json, os, socket, ssl, struct, sys, threading, time
from urllib.parse import urlsplit

GAME = 'Halo The Master Chief Collection'
LOOPBACK = ('localhost', '127.0.0.1', '::1')
SLOT_PREFIX = 'DLTest'
EXIT_REFUSED = 2


class Refused(Exception):
    pass


def check_host(url):
    """-> (scheme, host, port) for a loopback URL; raises Refused for anything else. Accepts `host`, `host:port`, `ws://host:port`, `wss://...`."""
    text = (url or '').strip()
    if not text:
        raise Refused('no server address')
    if '://' not in text:
        text = 'ws://' + text
    try:
        parts = urlsplit(text)
        host, port = parts.hostname, parts.port
    except ValueError:
        raise Refused(f'unparseable server address {url!r}')
    if parts.scheme not in ('ws', 'wss'):
        raise Refused(f'scheme {parts.scheme!r} not allowed')
    if parts.username is not None or parts.password is not None or '@' in parts.netloc:
        raise Refused('user-info in the address is not allowed')
    if host is None or host.lower() not in LOOPBACK:
        raise Refused(f'host {host!r} is not loopback: this tool only talks to a local test room')
    if parts.path not in ('', '/') or parts.query or parts.fragment:
        raise Refused('the address must be just host and port')
    return parts.scheme, host.lower(), port or 38281


def check_slot(name):
    if not isinstance(name, str) or not name.startswith(SLOT_PREFIX) or len(name) > 16 or not name.isascii() or not name.isprintable():
        raise Refused(f'slot {name!r} is not a throwaway slot (must start with {SLOT_PREFIX})')
    return name


# ---- a minimal RFC 6455 client (text frames only) ---------------------------------------------------------------------------
class WS:
    def __init__(self, scheme, host, port):
        raw = socket.create_connection((host, port), timeout=10)
        self.sock = ssl.create_default_context().wrap_socket(raw, server_hostname=host) if scheme == 'wss' else raw
        key = base64.b64encode(os.urandom(16)).decode()
        hostport = f'[{host}]:{port}' if ':' in host else f'{host}:{port}'
        self.sock.sendall((f'GET / HTTP/1.1\r\nHost: {hostport}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n'
                           f'Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n').encode())
        buf = b''
        while b'\r\n\r\n' not in buf:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise ConnectionError('closed during the handshake')
            buf += chunk
        head, self.buf = buf.split(b'\r\n\r\n', 1)
        if b' 101 ' not in head.split(b'\r\n')[0]:
            raise ConnectionError('websocket upgrade refused: ' + head.split(b'\r\n')[0].decode(errors='replace'))
        self.sock.settimeout(None)
        self.lock = threading.Lock()

    def _read(self, n):
        while len(self.buf) < n:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise ConnectionError('closed')
            self.buf += chunk
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def send(self, text, opcode=1):
        data = text.encode() if isinstance(text, str) else text
        mask = os.urandom(4)
        n = len(data)
        head = bytes([0x80 | opcode]) + (bytes([0x80 | n]) if n < 126 else bytes([0x80 | 126]) + struct.pack('>H', n) if n < 65536
                                         else bytes([0x80 | 127]) + struct.pack('>Q', n))
        with self.lock:
            self.sock.sendall(head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def recv(self):
        """next text message (str), answering pings; None when the server closed"""
        msg, opcode0 = b'', None
        while True:
            b0, b1 = self._read(2)
            fin, opcode, n = b0 & 0x80, b0 & 0x0F, b1 & 0x7F
            if n == 126:
                n = struct.unpack('>H', self._read(2))[0]
            elif n == 127:
                n = struct.unpack('>Q', self._read(8))[0]
            payload = self._read(n)
            if opcode == 8:
                return None
            if opcode == 9:
                self.send(payload, 10)
                continue
            if opcode == 10:
                continue
            if opcode in (1, 2):
                opcode0 = opcode
            msg += payload
            if fin:
                return msg.decode('utf-8', errors='replace')

    def close(self):
        try:
            self.send(b'', 8)
            self.sock.close()
        except OSError:
            pass


def connect_packet(slot, password, tags):
    return {'cmd': 'Connect', 'password': password, 'game': GAME, 'name': slot, 'uuid': 'dltest-probe-' + slot,
            'version': {'major': 1, 'minor': 2, 'build': 11, 'class': 'Version'}, 'items_handling': 0, 'tags': tags,
            'slot_data': False}


def bounce_packet(slot, now=None):
    return {'cmd': 'Bounce', 'tags': ['DeathLink'],
            'data': {'time': time.time() if now is None else now, 'source': slot, 'cause': f'{slot} died (probe)'}}


def connected_slot_name(reply):
    """the player name / alias the server assigned us, from a Connected reply; None if it cannot be told"""
    me = reply.get('slot')
    for p in reply.get('players', []):
        if p.get('slot') == me and p.get('team') == reply.get('team', 0):
            return p.get('name') or p.get('alias')
    return None


def main(argv):
    args = [a for a in argv if not a.startswith('--')]
    opts = {}
    it = iter(argv)
    for a in it:
        if a in ('--password', '--send-after', '--listen'):
            opts[a] = next(it, '')
    pos = [a for a in args if a not in opts.values()]
    if len(pos) != 2:
        print(__doc__)
        return 1
    try:
        scheme, host, port = check_host(pos[0])
        slot = check_slot(pos[1])
    except Refused as e:
        print(f'REFUSED: {e}')
        return EXIT_REFUSED
    tags = [] if '--no-tag' in argv else ['DeathLink']
    ws = WS(scheme, host, port)
    done = threading.Event()
    state = {'bad': False}

    def reader():
        while True:
            try:
                raw = ws.recv()
            except (ConnectionError, OSError):
                break
            if raw is None:
                break
            for pkt in json.loads(raw):
                cmd = pkt.get('cmd')
                if cmd == 'RoomInfo':
                    ws.send(json.dumps([connect_packet(slot, opts.get('--password', ''), tags)]))
                elif cmd == 'Connected':
                    name = connected_slot_name(pkt)
                    if name is not None and not name.startswith(SLOT_PREFIX):
                        print(f'REFUSED: the server says this slot is {name!r}, not a throwaway slot')
                        state['bad'] = True
                        done.set()
                        return
                    print(f'connected as {name or slot} (tags: {tags}); players: {[p.get("name") for p in pkt.get("players", [])]}')
                elif cmd == 'ConnectionRefused':
                    print('connection refused:', pkt.get('errors'))
                    done.set()
                    return
                elif cmd == 'Bounced':
                    print('BOUNCED', json.dumps({k: pkt.get(k) for k in ('tags', 'data')}))
                elif cmd == 'PrintJSON':
                    print('[chat]', ''.join(p.get('text', '') for p in pkt.get('data', [])))
        done.set()

    threading.Thread(target=reader, daemon=True).start()

    def send_death():
        ws.send(json.dumps([bounce_packet(slot)]))
        print('sent DeathLink')

    if '--send-after' in opts:
        threading.Timer(float(opts['--send-after']), send_death).start()
    if '--listen' in opts:
        done.wait(float(opts['--listen']))
    else:
        for line in sys.stdin:
            if done.is_set():
                break
            if line.strip() == 'send':
                send_death()
            elif line.strip() == 'quit':
                break
    ws.close()
    return EXIT_REFUSED if state['bad'] else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
