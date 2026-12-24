"""Read-only page: who is on the Minecraft server now, and when the others were last seen.

Online players come from the Server List Ping (no password needed, and it does not wake a
paused server). Last-seen times come from the player .dat files, mounted read-only.
"""

import gzip
import html
import json
import os
import socket
import struct
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from zoneinfo import ZoneInfo

PLAYERS_DIR = Path(os.environ.get("PLAYERS_DIR", "/players"))
MC_HOST = os.environ.get("MC_HOST", "minecraft-cappelli-tipici")
MC_PORT = int(os.environ.get("MC_PORT", "25565"))
ZONE = ZoneInfo(os.environ.get("TZ") or "Europe/Zurich")
PREFIX = "MC_WL_"


def whitelist():
    """(real name, username or UUID) for every MC_WL_FIRSTNAME_LASTNAME variable."""
    return [
        (key[len(PREFIX):].replace("_", " ").title(), value.strip())
        for key, value in os.environ.items()
        if key.startswith(PREFIX) and value.strip()
    ]


def varint(number):
    out = bytearray()
    while True:
        byte = number & 0x7F
        number >>= 7
        out.append(byte | (0x80 if number else 0))
        if not number:
            return bytes(out)


def read_exact(stream, size):
    data = stream.read(size)
    if len(data) != size:
        raise OSError("short read from server")
    return data


def read_varint(stream):
    number = 0
    for shift in range(0, 35, 7):
        byte = read_exact(stream, 1)[0]
        number |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return number
    raise OSError("bad varint from server")


def online_players():
    """{uuid: account name} of connected players, or None if the server does not answer."""
    host = MC_HOST.encode()
    # Handshake (protocol -1, next state 1 = status) followed by the status request.
    handshake = b"\x00" + varint(0xFFFFFFFF) + varint(len(host)) + host + struct.pack(">H", MC_PORT) + b"\x01"
    try:
        with socket.create_connection((MC_HOST, MC_PORT), timeout=3) as sock, sock.makefile("rb") as stream:
            sock.sendall(varint(len(handshake)) + handshake + b"\x01\x00")
            read_varint(stream)  # packet length
            read_varint(stream)  # packet id
            status = json.loads(read_exact(stream, read_varint(stream)))
        return {p["id"]: p["name"] for p in status["players"].get("sample", [])}
    except (OSError, ValueError, KeyError):
        return None


def saved_players():
    """{uuid: (account name, last seen in ms)} from the NBT player files."""
    players = {}
    for path in PLAYERS_DIR.glob("*.dat"):
        try:
            data = gzip.decompress(path.read_bytes())
        except (OSError, EOFError):
            continue  # being rewritten by the server; the next reload gets it
        name, seen = None, None
        # NBT tag: type byte, 2-byte key length, key, value.
        at = data.find(b"\x08\x00\x0dlastKnownName")
        if at >= 0:
            at += 16
            size = struct.unpack_from(">H", data, at)[0]
            name = data[at + 2:at + 2 + size].decode("utf-8", "replace")
        at = data.find(b"\x04\x00\x08LastSeen")
        if at >= 0:
            seen = struct.unpack_from(">q", data, at + 11)[0]
        players[path.stem] = (name, seen)
    return players


def collect():
    """Return (server reachable, rows) where a row is (real name, account, online, last seen ms)."""
    online = online_players()
    reachable = online is not None
    online = online or {}
    saved = saved_players()
    by_name = {name.lower(): uuid for uuid, (name, _) in saved.items() if name}
    rows, listed = [], set()
    for real, ident in whitelist():
        is_uuid = len(ident) == 36 and ident.count("-") == 4
        uuid = ident.lower() if is_uuid else by_name.get(ident.lower())
        account, seen = saved.get(uuid, (None, None))
        account = online.get(uuid) or account or (None if is_uuid else ident)
        rows.append((real, account, uuid in online, seen))
        listed.add(uuid)
    for uuid in (saved.keys() | online.keys()) - listed:
        account, seen = saved.get(uuid, (None, None))
        rows.append((None, online.get(uuid) or account or uuid, uuid in online, seen))
    return reachable, rows


def when(millis):
    if not millis:
        return "never joined"
    return datetime.fromtimestamp(millis / 1000, ZONE).strftime("%a %d %b %Y, %H:%M")


def table(rows, last_column):
    if not rows:
        return "<p class=none>Nobody.</p>"
    head = "<tr><th>Name<th>Account" + ("<th>Last seen (Zurich)" if last_column else "")
    body = "".join(
        f"<tr><td>{html.escape(real or 'Unknown')}<td>{html.escape(account or '-')}"
        + (f"<td>{when(seen)}" if last_column else "")
        for real, account, _, seen in rows
    )
    return f"<table>{head}{body}</table>"


def page():
    reachable, rows = collect()
    on = sorted((r for r in rows if r[2]), key=lambda r: r[0] or r[1])
    off = sorted((r for r in rows if not r[2]), key=lambda r: r[3] or 0, reverse=True)
    now = datetime.now(ZONE).strftime("%H:%M:%S")
    warning = "" if reachable else "<p class=warn>The server is not answering, so nobody can be shown as online.</p>"
    return f"""<!doctype html>
<html lang=en><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1">
<meta http-equiv=refresh content=30>
<title>Cappelli Tipici players</title>
<style>
:root{{color-scheme:light dark}}
body{{font:16px/1.5 system-ui,sans-serif;max-width:40rem;margin:2rem auto;padding:0 1rem}}
table{{width:100%;border-collapse:collapse}}
th,td{{text-align:left;padding:.4rem .5rem;border-bottom:1px solid #8884}}
.warn{{color:#c33}} .none,footer{{opacity:.65}}
</style>
<h1>Cappelli Tipici</h1>{warning}
<h2>Online ({len(on)})</h2>{table(on, False)}
<h2>Offline ({len(off)})</h2>{table(off, True)}
<footer><p>Updated {now}, reloads every 30 seconds.</footer>
"""


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/":
            self.send_error(404)
            return
        body = page().encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8080), Handler).serve_forever()
