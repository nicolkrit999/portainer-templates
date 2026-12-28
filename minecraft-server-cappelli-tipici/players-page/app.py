"""View-only admin page for the Minecraft server.

Sources: Server List Ping (online players, version), RCON (tick rate, plugins; only read
commands are ever sent), and read-only mounts of the player files, statistics, server logs
and backups. The only things written are the 90-day session history and the alert state
(notify.py) in HISTORY_DIR.
"""

import gzip
import html
import json
import os
import re
import socket
import struct
import sys
import threading
import time
from datetime import date, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from zoneinfo import ZoneInfo

import notify

ENV = os.environ.get
PLAYERS_DIR = Path(ENV("PLAYERS_DIR", "/players"))
STATS_DIR = Path(ENV("STATS_DIR", "/stats"))
LOGS_DIR = Path(ENV("LOGS_DIR", "/logs"))
BACKUPS_DIR = Path(ENV("BACKUPS_DIR", "/backups"))
HISTORY_FILE = Path(ENV("HISTORY_DIR", "/history")) / "sessions.json"
MC_HOST = ENV("MC_HOST", "minecraft-cappelli-tipici")
MC_PORT = int(ENV("MC_PORT", "25565"))
RCON_PORT = int(ENV("RCON_PORT", "25575"))
RCON_PASSWORD = ENV("RCON_PASSWORD", "")
ZONE = ZoneInfo(ENV("TZ") or "Europe/Zurich")
PREFIX = "MC_WL_"
KEEP_DAYS = 90
BACKUP_MAX_AGE_HOURS = 26


# ---------------------------------------------------------------- server protocols

def read_exact(stream, size):
    data = stream.read(size)
    if len(data) != size:
        raise OSError("short read from server")
    return data


def varint(number):
    out = bytearray()
    while True:
        byte = number & 0x7F
        number >>= 7
        out.append(byte | (0x80 if number else 0))
        if not number:
            return bytes(out)


def read_varint(stream):
    number = 0
    for shift in range(0, 35, 7):
        byte = read_exact(stream, 1)[0]
        number |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return number
    raise OSError("bad varint from server")


def ping():
    """Server List Ping status, or None. Needs no password and does not wake a paused server."""
    host = MC_HOST.encode()
    handshake = b"\x00" + varint(0xFFFFFFFF) + varint(len(host)) + host + struct.pack(">H", MC_PORT) + b"\x01"
    try:
        with socket.create_connection((MC_HOST, MC_PORT), timeout=3) as sock, sock.makefile("rb") as stream:
            sock.sendall(varint(len(handshake)) + handshake + b"\x01\x00")
            read_varint(stream)  # packet length
            read_varint(stream)  # packet id
            status = json.loads(read_exact(stream, read_varint(stream)))
        return {
            "version": status["version"]["name"],
            "max": status["players"]["max"],
            "online": {p["id"]: p["name"] for p in status["players"].get("sample", [])},
        }
    except (OSError, ValueError, KeyError):
        return None


class Rcon:
    """One persistent connection, because the server logs every new RCON connection."""

    def __init__(self):
        self.sock = self.stream = None
        self.lock = threading.Lock()

    def _send(self, kind, body):
        packet = struct.pack("<ii", 1, kind) + body.encode() + b"\x00\x00"
        self.sock.sendall(struct.pack("<i", len(packet)) + packet)
        size = struct.unpack("<i", read_exact(self.stream, 4))[0]
        reply = read_exact(self.stream, size)
        if struct.unpack_from("<i", reply)[0] == -1:
            raise OSError("RCON password rejected")
        return reply[8:-2].decode("utf-8", "replace")

    def _close(self):
        for thing in (self.stream, self.sock):
            if thing:
                thing.close()
        self.sock = self.stream = None

    def command(self, text):
        """Reply with colour codes, or None."""
        if not RCON_PASSWORD:
            return None
        with self.lock:
            for _ in range(2):  # the second try reconnects after a server restart
                try:
                    if not self.sock:
                        self.sock = socket.create_connection((MC_HOST, RCON_PORT), timeout=5)
                        self.stream = self.sock.makefile("rb")
                        self._send(3, RCON_PASSWORD)
                    return self._send(2, text)
                except (OSError, struct.error):
                    self._close()
        return None


RCON = Rcon()


def plain(text):
    return re.sub("\u00a7.", "", text or "")


def performance():
    """(tick rates over 1, 5 and 15 min, [(avg, min, max) ms per tick over 5 s, 10 s and 1 min])."""
    rates = re.findall(r"\*?([\d.]+)", plain(RCON.command("tps")).split(":", 1)[-1])
    times = re.findall(r"([\d.]+)/([\d.]+)/([\d.]+)", plain(RCON.command("mspt")))
    return rates[:3], times[:3]


VERSIONS = {}


def plugins():
    """[(name, loaded, version)]. The server colours loaded plugins green and failed ones red."""
    listing = RCON.command("plugins")
    if listing is None:
        return None
    listing = re.sub("\u00a7x(\u00a7[0-9a-fA-F]){6}", "", listing)
    found = []
    for colour, name in re.findall("\u00a7([ac])\\*?([A-Za-z0-9_.-]+)", listing):
        if name not in VERSIONS:
            version = re.search(r"version\s+(\S+)", plain(RCON.command(f"version {name}")))
            if version:
                VERSIONS[name] = version.group(1)
        found.append((name, colour == "a", VERSIONS.get(name, "?")))
    return sorted(found, key=lambda p: p[0].lower())


# ---------------------------------------------------------------- files

def nbt(data, at, kind):
    """Decode one NBT payload of the given tag type, returning (value, next offset)."""
    if kind in (1, 2, 3, 4, 5, 6):
        code = ">" + "bhiqfd"[kind - 1]
        return struct.unpack_from(code, data, at)[0], at + struct.calcsize(code)
    if kind in (7, 11, 12):  # byte, int and long arrays: not needed, only skipped
        size = struct.unpack_from(">i", data, at)[0]
        return None, at + 4 + size * {7: 1, 11: 4, 12: 8}[kind]
    if kind == 8:
        size = struct.unpack_from(">H", data, at)[0]
        return data[at + 2:at + 2 + size].decode("utf-8", "replace"), at + 2 + size
    if kind == 9:
        item, size = data[at], struct.unpack_from(">i", data, at + 1)[0]
        at += 5
        items = []
        for _ in range(size):
            value, at = nbt(data, at, item)
            items.append(value)
        return items, at
    if kind == 10:
        compound = {}
        while data[at]:
            child = data[at]
            size = struct.unpack_from(">H", data, at + 1)[0]
            key = data[at + 3:at + 3 + size].decode("utf-8", "replace")
            compound[key], at = nbt(data, at + 3 + size, child)
        return compound, at + 1
    raise ValueError(f"unknown NBT tag {kind}")


def saved_players():
    """{uuid: {name, seen, pos, world}} from the player .dat files."""
    players = {}
    for path in PLAYERS_DIR.glob("*.dat"):
        try:
            data = gzip.decompress(path.read_bytes())
            root, _ = nbt(data, 3 + struct.unpack_from(">H", data, 1)[0], data[0])
        except (OSError, EOFError, ValueError, IndexError, struct.error):
            continue  # being rewritten by the server; the next reload gets it
        players[path.stem] = {
            "name": root.get("bukkit", {}).get("lastKnownName"),
            "seen": root.get("Paper", {}).get("LastSeen"),
            "pos": root.get("Pos"),
            "world": root.get("Dimension"),
        }
    return players


def stats(uuid):
    """(seconds played, deaths, mobs killed, blocks mined) or None."""
    try:
        data = json.loads((STATS_DIR / f"{uuid}.json").read_text())["stats"]
    except (OSError, ValueError, KeyError):
        return None
    custom = data.get("minecraft:custom", {})
    return (
        custom.get("minecraft:play_time", 0) // 20,
        custom.get("minecraft:deaths", 0),
        custom.get("minecraft:mob_kills", 0),
        sum(data.get("minecraft:mined", {}).values()),
    )


def backups():
    """[(modified time, size)] newest first."""
    found = []
    for path in BACKUPS_DIR.glob("world-*.tar.gz"):
        try:
            info = path.stat()
        except OSError:
            continue  # pruned while listing
        found.append((info.st_mtime, info.st_size))
    return sorted(found, reverse=True)


# ---------------------------------------------------------------- session history

LINE = re.compile(r"^\[(\d\d:\d\d:\d\d)\] \[[^\]]*\]: (.*)$")
JOIN = re.compile(r"^(?:System chat: )?(\.?[A-Za-z0-9_]{1,32}) (joined|left) the game$")


def log_files():
    """(day, path) in the order they were written. Log lines only carry the time of day."""
    rotated = []
    for path in LOGS_DIR.glob("*.log.gz"):
        match = re.match(r"(\d{4}-\d\d-\d\d)-(\d+)\.log\.gz$", path.name)
        if match:
            rotated.append((date.fromisoformat(match.group(1)), int(match.group(2)), path))
    files = [(day, path) for day, _, path in sorted(rotated)]
    latest = LOGS_DIR / "latest.log"
    if latest.exists():
        files.append((datetime.fromtimestamp(latest.stat().st_mtime, ZONE).date(), latest))
    return files


def log_sessions():
    """{"name|start": end} in epoch seconds. End is None while open, 0 if it was never logged."""
    sessions, open_at = {}, {}
    for day, path in log_files():
        try:
            raw = path.read_bytes()
            text = (gzip.decompress(raw) if path.suffix == ".gz" else raw).decode("utf-8", "replace")
        except (OSError, EOFError):
            continue
        for line in text.splitlines():
            match = LINE.match(line)
            if not match:
                continue
            clock, message = match.groups()
            at = int(datetime.combine(day, datetime.strptime(clock, "%H:%M:%S").time(), ZONE).timestamp())
            if message.startswith("Starting minecraft server"):
                for name, start in open_at.items():  # the server died without logging the leave
                    sessions[f"{name}|{start}"] = 0
                open_at.clear()
                continue
            event = JOIN.match(message)
            if not event:
                continue
            name, verb = event.groups()
            if verb == "joined":
                open_at[name] = at
                sessions[f"{name}|{at}"] = None
            elif name in open_at:
                sessions[f"{name}|{open_at.pop(name)}"] = at
    return sessions


HISTORY = {}


def update_history():
    """Merge what the logs hold into the saved history and drop anything older than 90 days."""
    global HISTORY
    try:
        saved = json.loads(HISTORY_FILE.read_text())
    except FileNotFoundError:
        saved = {}
    merged = dict(saved)
    for key, end in log_sessions().items():
        if end is not None or key not in merged:
            merged[key] = end
    oldest = (datetime.now(ZONE) - timedelta(days=KEEP_DAYS)).timestamp()
    merged = {k: v for k, v in merged.items() if int(k.rsplit("|", 1)[1]) >= oldest}
    if merged != saved:
        temporary = HISTORY_FILE.with_suffix(".tmp")
        temporary.write_text(json.dumps(merged))
        temporary.replace(HISTORY_FILE)
    HISTORY = merged


def keep_history():
    while True:
        try:
            update_history()
        except Exception as error:  # keep the loop alive; the log shows the cause
            print(f"history update failed: {error!r}", flush=True)
        time.sleep(60)


# ---------------------------------------------------------------- page

def whitelist():
    """(real name, username or UUID) for every MC_WL_FIRSTNAME_LASTNAME variable."""
    return [
        (key[len(PREFIX):].replace("_", " ").title(), value.strip())
        for key, value in os.environ.items()
        if key.startswith(PREFIX) and value.strip()
    ]


def collect(online):
    """One dict per whitelisted or previously seen player."""
    saved = saved_players()
    by_name = {p["name"].lower(): uuid for uuid, p in saved.items() if p["name"]}
    wanted = []
    for real, ident in whitelist():
        is_uuid = len(ident) == 36 and ident.count("-") == 4
        uuid = ident.lower() if is_uuid else by_name.get(ident.lower())
        wanted.append((real, uuid, None if is_uuid else ident))
    listed = {uuid for _, uuid, _ in wanted}
    wanted += [(None, uuid, None) for uuid in (saved.keys() | online.keys()) - listed]
    rows = []
    for real, uuid, username in wanted:
        player = saved.get(uuid, {})
        account = online.get(uuid) or player.get("name") or username
        rows.append({
            "id": uuid or account, "real": real or "Unknown", "account": account,
            "online": uuid in online, "seen": player.get("seen"),
            "pos": player.get("pos"), "world": player.get("world"), "stats": stats(uuid),
        })
    return rows


def esc(value):
    return html.escape(str(value))


def moment(seconds):
    return datetime.fromtimestamp(seconds, ZONE).strftime("%a %d %b, %H:%M")


def duration(seconds):
    hours, minutes = divmod(int(seconds) // 60, 60)
    return f"{hours} h {minutes} min" if hours else f"{minutes} min"


def size_text(size):
    return f"{size / 1024 ** 3:.2f} GB" if size >= 1024 ** 3 else f"{size / 1024 ** 2:.0f} MB"


def facts(pairs):
    return "<dl>" + "".join(f"<dt>{k}<dd>{v}" for k, v in pairs) + "</dl>"


def session_table(player):
    account = (player["account"] or "").lower()
    found = sorted(
        ((int(start), end) for name, start, end in
         ((*key.rsplit("|", 1), end) for key, end in HISTORY.items())
         if name.lower() == account),
        reverse=True,
    )
    if not found:
        return "<p class=muted>No sessions recorded in the last 90 days.</p>"
    body = ""
    for start, end in found:
        if end:
            length = duration(end - start)
        else:
            length = "playing now" if end is None and player["online"] else "unknown"
        body += f"<tr><td>{moment(start)}<td>{moment(end) if end else '-'}<td>{length}"
    return f"<div class=scroll><table><tr><th>Joined<th>Left<th>Duration{body}</table></div>"


def player_card(player):
    if player["online"]:
        when = "<span class=ok>online now</span>"
    elif player["seen"]:
        when = f"last seen {moment(player['seen'] / 1000)}"
    else:
        when = "never joined"
    pairs = []
    if player["stats"]:
        played, deaths, kills, mined = player["stats"]
        pairs += [("Playtime", duration(played)), ("Deaths", deaths),
                  ("Mobs killed", kills), ("Blocks mined", f"{mined:,}")]
    if player["pos"]:
        world = {"minecraft:overworld": "Overworld", "minecraft:the_nether": "Nether",
                 "minecraft:the_end": "The End"}.get(player["world"], player["world"])
        x, y, z = (round(v) for v in player["pos"])
        pairs.append(("Last saved position", esc(f"{world}: {x}, {y}, {z}")))
    body = facts(pairs) if pairs else ""
    return (f"<details id=\"p-{esc(player['id'])}\"><summary><b>{esc(player['real'])}</b> "
            f"<span class=muted>{esc(player['account'] or '')}</span><span class=when>{when}</span></summary>"
            f"{body}<h3>Sessions (90 days)</h3>{session_table(player)}</details>")


def rated(value, good, medium):
    """Colour a number. good and medium are tests for those two bands; anything else is bad."""
    number = float(value)
    level = "ok" if good(number) else "mid" if medium(number) else "bad"
    return f"<span class={level}>{esc(value)}</span>"


def bands(good, medium, bad):
    return (f"<p class=bands><span class=ok>Good: {good}</span> · <span class=mid>Medium: {medium}</span>"
            f" · <span class=bad>Bad: {bad}</span></p>")


def performance_section(online_count):
    rates, times = performance()
    if not rates and not times:
        return "<p class=muted>Performance figures are not available right now.</p>"
    idle = "" if online_count else (
        "<p class=muted>Nobody is online. After 5 minutes the server pauses, so these figures "
        "describe an idle server, not how it copes with players.</p>")
    rate_cells = "".join(
        f"<td>{rated(r, lambda n: n >= 19.5, lambda n: n >= 17)}" for r in rates)
    cost = lambda v: rated(v, lambda n: n <= 35, lambda n: n <= 50)
    time_rows = "".join(
        f"<tr><td>{window}<td>{cost(avg)}<td>{esc(low)}<td>{esc(high)}"
        for window, (avg, low, high) in zip(("5 seconds", "10 seconds", "1 minute"), times))
    return (
        f"{idle}<h3>Ticks per second (TPS)</h3>"
        "<p class=muted>The game advances in steps called ticks, 20 per second at full speed. Below 20 "
        "the whole world runs in slow motion: mobs, redstone, crops.</p>"
        f"<table><tr><th>Last 1 min<th>Last 5 min<th>Last 15 min<tr>{rate_cells}</table>"
        + bands("19.5 to 20", "17 to 19.5", "below 17")
        + "<h3>Milliseconds per tick (MSPT)</h3>"
        "<p class=muted>How long the server needs to compute one tick. It has 50 ms per tick, so this "
        "shows the spare room left before TPS drops. <b>The average is what matters most</b>, and the "
        "ranges below apply to the average only. A single high slowest value is a brief stutter, for "
        "example when the server wakes up or loads new terrain.</p>"
        f"<table><tr><th>Over the last<th>Average<th>Fastest<th>Slowest{time_rows}</table>"
        + bands("average up to 35 ms", "35 to 50 ms", "above 50 ms")
    )


def server_section(status, online_count):
    if not status:
        return "<p class=bad>The server is not answering, so nobody can be shown as online.</p>"
    return facts([
        ("Status", "<span class=ok>running</span>"),
        ("Version", esc(status["version"])),
        ("Players", f"{online_count} of {esc(status['max'])}"),
    ]) + performance_section(online_count)


def backup_section():
    found = backups()
    if not found:
        return "<p class=bad>No backups found.</p>"
    newest, size = found[0]
    warning = ""
    if time.time() - newest > BACKUP_MAX_AGE_HOURS * 3600:
        warning = f"<p class=bad>The newest backup is more than {BACKUP_MAX_AGE_HOURS} hours old.</p>"
    return warning + facts([
        ("Newest", f"{moment(newest)}, {size_text(size)}"),
        ("Kept", f"{len(found)} backups, {size_text(sum(s for _, s in found))} in total"),
    ])


def plugin_section():
    found = plugins()
    if found is None:
        return "<p class=muted>Not available while the server is not answering.</p>"
    failed = [name for name, loaded, _ in found if not loaded]
    summary = (f"<span class=bad>{len(failed)} not loaded: {esc(', '.join(failed))}</span>" if failed
               else f"<span class=ok>all {len(found)} loaded</span>")
    body = "".join(
        f"<tr><td>{esc(name)}<td>{esc(version)}<td class={'ok' if loaded else 'bad'}>"
        f"{'loaded' if loaded else 'not loaded'}" for name, loaded, version in found
    )
    return (f"<details id=plugins><summary>Plugins<span class=when>{summary}</span></summary>"
            f"<div class=scroll><table><tr><th>Plugin<th>Version<th>State{body}</table></div></details>")


def map_section():
    host = esc(ENV("MC_MAP_HOST", ""))
    return (f"<p><a href=\"https://{host}\">Live map</a> "
            "<span class=muted>(asks for a password from outside home)</span></p>")


def join_section():
    host = esc(ENV("MC_PUBLIC_HOST", ""))
    pairs = [("Java (PC)", f"server address <code>{host}:52713</code>"),
             ("Bedrock (phone, Windows)", f"address <code>{host}</code>, port <code>52714</code>")]
    friend = ENV("MC_CONSOLE_FRIEND")
    if friend:
        pairs.append(("Console", f"add the Xbox friend <code>{esc(friend)}</code>, then join from the friends list"))
    return (f"<details id=join><summary>How to join</summary>{facts(pairs)}"
            "<p class=muted>New players must be added to the whitelist first.</p></details>")


STYLE = """
:root{color-scheme:light dark;--line:#8884;--ok:#1a7f37;--bad:#c62828;--mid:#9a6700}
@media(prefers-color-scheme:dark){:root{--ok:#57d977;--bad:#ff7b72;--mid:#e3b341}}
body{font:16px/1.5 system-ui,sans-serif;max-width:44rem;margin:1.5rem auto;padding:0 1rem}
h1{margin:0 0 1rem}h2{font-size:1.15rem;margin:1.8rem 0 .5rem}h3{font-size:1rem;margin:1rem 0 .3rem}
details{border:1px solid var(--line);border-radius:.5rem;padding:.5rem .8rem;margin:.5rem 0}
summary{cursor:pointer}code{user-select:all}.when{float:right;font-size:.9rem}
dl{display:grid;grid-template-columns:auto 1fr;gap:.2rem 1rem;margin:.6rem 0}dt{opacity:.65}dd{margin:0}
table{width:100%;border-collapse:collapse;font-size:.95rem}
th,td{text-align:left;padding:.3rem .4rem;border-bottom:1px solid var(--line)}
.scroll{overflow-x:auto;max-height:22rem;overflow-y:auto}
.ok{color:var(--ok)}.bad{color:var(--bad)}.mid{color:var(--mid)}.bands{font-size:.9rem;margin:.3rem 0 1rem}.muted,footer{opacity:.65}
@media(max-width:30rem){.when{float:none;display:block}}
"""

# Reloads every 30 seconds and re-opens whatever was open before.
SCRIPT = """
const boxes=[...document.querySelectorAll('details')];
const open=new Set(JSON.parse(sessionStorage.getItem('open')||'[]'));
boxes.forEach(d=>{d.open=open.has(d.id);d.addEventListener('toggle',()=>
sessionStorage.setItem('open',JSON.stringify(boxes.filter(b=>b.open).map(b=>b.id))))});
setTimeout(()=>location.reload(),30000);
"""


def page():
    status = ping()
    online = status["online"] if status else {}
    rows = collect(online)
    on = sorted((r for r in rows if r["online"]), key=lambda r: r["real"])
    off = sorted((r for r in rows if not r["online"]), key=lambda r: r["seen"] or 0, reverse=True)
    now = datetime.now(ZONE).strftime("%H:%M:%S")
    return f"""<!doctype html>
<html lang=en><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1">
<title>Cappelli Tipici</title>
<style>{STYLE}</style>
<h1>Cappelli Tipici</h1>
<h2>Online ({len(on)})</h2>{"".join(map(player_card, on)) or "<p class=muted>Nobody.</p>"}
<h2>Offline ({len(off)})</h2>{"".join(map(player_card, off))}
<h2>Server</h2>{server_section(status, len(online))}{plugin_section()}
<h2>Backups</h2>{backup_section()}
<h2>More</h2>{map_section()}{join_section()}
<footer><p>Times are Zurich time. Updated {now}, reloads every 30 seconds.</footer>
<script>{SCRIPT}</script>
"""


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path not in ("/", "/health"):
            self.send_error(404)
            return
        # /health stays off the game server, so the container check costs it nothing.
        body = b"ok" if self.path == "/health" else page().encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    threading.Thread(target=keep_history, daemon=True).start()
    notify.start(sys.modules[__name__])
    ThreadingHTTPServer(("0.0.0.0", 8080), Handler).serve_forever()
