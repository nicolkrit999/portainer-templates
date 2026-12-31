"""Discord alerts, checked once a minute. Server down/up is not here: Uptime Kuma does that,
because it keeps running when this stack does not.
"""

import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

ENV = os.environ.get
WEBHOOK = ENV("MC_DISCORD_WEBHOOK", "")
SERVER_NAME = ENV("MC_SERVER_NAME") or "Minecraft"
MC_VERSION = ENV("MC_VERSION", "")
# Same list the server installs from; ":beta" style suffixes are not part of the project name.
PLUGINS = [p.split(":")[0] for p in ENV("MC_PLUGINS", "").split(",") if p]
# Installed by direct URL, so not in MC_PLUGINS, but an upgrade needs them too.
EXTRA_PLUGINS = [p for p in ENV("MC_EXTRA_PLUGINS", "").split(",") if p]
RELAY_LOG = Path(ENV("RELAY_LOGS_DIR", "/relay-logs")) / "latest.log"

RELAY_SILENT_SECONDS = 15 * 60
FRIEND_QUIET_SECONDS = 15 * 60
FRIEND_LASTING_SECONDS = 30 * 60
SMALL_BACKUP_RATIO = 0.5
VERSION_CHECK_SECONDS = 12 * 3600
STRANGER_REPEAT_SECONDS = 3600
WEEKLY_DAY, WEEKLY_HOUR = 6, 18  # Sunday 18:00

CLOCK = re.compile(r"^\[(\d\d):(\d\d):(\d\d)")
JAVA_LOGIN = re.compile(r"UUID of player (\S+) is (\S+)")
# The server's rejection text is set in the compose entrypoint; the English default applies until spigot.yml exists.
NOT_WHITELISTED = re.compile(r"not whitelisted|Non sei nella whitelist")
BEDROCK_REFUSED = re.compile(
    rf"\[Geyser-Spigot\] (.+?) has disconnected from the Java server because of .*(?:{NOT_WHITELISTED.pattern})")
PLUGIN_FAILED = re.compile(r"(Could not load '[^']+'|Error occurred while enabling \S+)")


def get_json(url):
    request = urllib.request.Request(url, headers={"User-Agent": "mc-notify"})
    with urllib.request.urlopen(request, timeout=20) as reply:
        return json.load(reply)


def send(text, mention):
    body = {"content": text[:2000], "allowed_mentions": {"parse": ["everyone"] if mention else []}}
    request = urllib.request.Request(
        WEBHOOK, data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "User-Agent": "mc-notify"})
    with urllib.request.urlopen(request, timeout=20):
        pass


def queue(state, text, mention=False):
    head = "@here " if mention else ""
    state.setdefault("pending", []).append([f"{head}**[{SERVER_NAME}]** {text}", mention])


def flush(state):
    """Send in order and keep whatever Discord did not take for the next round."""
    while state.get("pending"):
        try:
            send(*state["pending"][0])
        except OSError as error:  # the webhook URL is secret, so only the error type is logged
            print(f"discord send failed: {type(error).__name__}", flush=True)
            return
        state["pending"].pop(0)
        time.sleep(1)


def new_lines(state, key, path):
    """Complete lines appended since the last call. The first call starts at the end of the file."""
    try:
        with path.open("rb") as stream:
            info = os.fstat(stream.fileno())
            inode, offset = state.get(key, [info.st_ino, info.st_size])
            if inode != info.st_ino or info.st_size < offset:  # rotated
                offset = 0
            stream.seek(offset)
            data = stream.read()
    except FileNotFoundError:
        return []
    complete = data.rfind(b"\n") + 1
    state[key] = [info.st_ino, offset + complete]
    return data[:complete].decode("utf-8", "replace").splitlines()


def seconds_of_day(line):
    match = CLOCK.match(line)
    return int(match[1]) * 3600 + int(match[2]) * 60 + int(match[3]) if match else None


def stranger(state, name, how):
    if ENV("MC_MAINTENANCE") == "true":  # whitelisted players are refused on purpose
        return
    last = state.setdefault("strangers", {})
    if time.time() - last.get(name, 0) < STRANGER_REPEAT_SECONDS:
        return
    last[name] = time.time()
    queue(state, f"`{name}` ({how}) tried to join but is not on the whitelist.")


def bedrock_id(gamertag):
    try:
        xuid = int(get_json(f"https://api.geysermc.org/v2/xbox/xuid/{urllib.parse.quote(gamertag)}")["xuid"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    digits = f"{xuid:016x}"
    return f"00000000-0000-0000-{digits[:4]}-{digits[4:]}"


def check_server_log(app, state):
    login = None  # (name, second of day) of the last Java authentication
    for line in new_lines(state, "server_log", app.LOGS_DIR / "latest.log"):
        if "System chat:" in line or "]: <" in line:  # player chat must not trigger alerts
            continue
        if match := JAVA_LOGIN.search(line):
            login = (match[1], seconds_of_day(line))
        elif match := BEDROCK_REFUSED.search(line):
            ident = bedrock_id(match[1])
            stranger(state, match[1], f"Bedrock, whitelist ID {ident}" if ident else "Bedrock")
        elif "Disconnecting" in line and NOT_WHITELISTED.search(line):
            now = seconds_of_day(line)
            if login and now is not None and login[1] is not None and 0 <= now - login[1] <= 10:
                stranger(state, login[0], "Java")
            login = None
        elif match := PLUGIN_FAILED.search(line):
            queue(state, f"A plugin failed to load: {match[1]}. Check the server log.", mention=True)


def check_plugins(app, state):
    listing = app.plugins()
    if listing is None:
        return
    failed = [name for name, loaded, _ in listing if not loaded]
    if failed and failed != state.get("failed_plugins"):
        queue(state, f"Plugins not loaded: {', '.join(failed)}.", mention=True)
    state["failed_plugins"] = failed


def check_relay(state):
    """The relay logs "Updated session!" every 30 seconds while console players can join."""
    lines = new_lines(state, "relay_log", RELAY_LOG)
    now = time.time()
    for line in lines:
        if "/ERROR]" in line or "/WARN]" in line:
            state["relay_error"] = line.split("] ", 1)[-1][:300]
        if "friend" in line.lower() and ("/ERROR]" in line or "/WARN]" in line):
            if now - state.get("friend_last", 0) > FRIEND_QUIET_SECONDS:
                state["friend_since"] = now
            state["friend_last"] = now
            state["friend_text"] = line.split("] ", 1)[-1][:300]
    published = any("Updated session!" in line for line in lines)
    # A single friend error is usually a network blip that the relay retries, so only a lasting one alerts.
    # The relay logs nothing when a friend action succeeds, so a quiet spell is the only sign of recovery.
    quiet = now - state.get("friend_last", 0) > FRIEND_QUIET_SECONDS
    lasting = state.get("friend_last", 0) - state.get("friend_since", 0) >= FRIEND_LASTING_SECONDS
    if not quiet and lasting and not state.get("friend_down"):
        state["friend_down"] = True
        queue(state, f"Console relay has had friend errors for {FRIEND_LASTING_SECONDS // 60} minutes: "
              f"{state['friend_text']}", mention=True)
    elif quiet and published and state.pop("friend_down", False):
        queue(state, "Console relay friend errors have stopped.")
    if published:
        state["relay_ok"] = now
        if state.pop("relay_down", False):
            queue(state, "Console relay is working again: Switch and other consoles can join.")
    elif now - state.setdefault("relay_ok", now) > RELAY_SILENT_SECONDS and not state.get("relay_down"):
        state["relay_down"] = True
        queue(state, f"Console relay has not published the session for {RELAY_SILENT_SECONDS // 60} minutes, "
              f"so consoles may not be able to join. Last relay warning: {state.get('relay_error', 'none')}",
              mention=True)


def check_backups(app, state):
    found = app.backups()
    old = not found or time.time() - found[0][0] > app.BACKUP_MAX_AGE_HOURS * 3600
    if old and not state.get("backup_old"):
        queue(state, f"No world backup in the last {app.BACKUP_MAX_AGE_HOURS} hours.", mention=True)
    elif state.get("backup_old") and not old:
        queue(state, "World backups are running again.")
    state["backup_old"] = old
    if len(found) < 2:
        return
    (newest, size), (_, previous) = found[0], found[1]
    # Wait until the file has stopped growing.
    if time.time() - newest > 600 and state.get("backup_checked") != newest:
        state["backup_checked"] = newest
        if size < previous * SMALL_BACKUP_RATIO:
            queue(state, f"The newest backup is much smaller than the one before "
                  f"({app.size_text(size)} against {app.size_text(previous)}). Check the world.", mention=True)


def release(version):
    """(26, 3) for "26.3", None for pre-releases and anything unexpected."""
    return tuple(map(int, version.split("."))) if re.fullmatch(r"\d+(\.\d+)*", version) else None


def citizens_supports(version):
    """Citizens is not on Modrinth: its source has one vX_Y_R1 folder per supported X.Y."""
    folder = "v{}_{}_R1".format(*release(version + ".0")[:2])
    try:
        get_json(f"https://api.github.com/repos/CitizensDev/Citizens2/contents/{folder}")
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return False
        raise
    return True


def upgrade_target():
    """Newest stable Paper version above MC_VERSION that every plugin supports, or None."""
    current = release(MC_VERSION)
    if not current or not PLUGINS:
        return None
    paper = "https://fill.papermc.io/v3/projects/paper"
    listed = [v for group in get_json(paper)["versions"].values() for v in group]
    newer = sorted((v for v in listed if (release(v) or ()) > current), key=release, reverse=True)
    if not newer:
        return None
    supported = []
    for project in PLUGINS + [p for p in EXTRA_PLUGINS if p != "citizens"]:
        builds = get_json(f"https://api.modrinth.com/v2/project/{project}/version")
        supported.append({game for build in builds if set(build["loaders"]) & {"paper", "spigot", "bukkit"}
                          for game in build["game_versions"]})
    for version in newer:
        if all(version in games for games in supported):
            if get_json(f"{paper}/versions/{version}/builds/latest")["channel"] == "STABLE":
                if "citizens" not in EXTRA_PLUGINS or citizens_supports(version):
                    return version
    return None


def check_version(state):
    if time.time() - state.get("version_checked", 0) < VERSION_CHECK_SECONDS:
        return
    state["version_checked"] = time.time()
    target = upgrade_target()
    if target and target != state.get("version_notified"):
        queue(state, f"Minecraft {target} can be installed (now {MC_VERSION}): a stable Paper build exists and "
              f"every plugin supports it. Back up first.")
        state["version_notified"] = target


def weekly_summary(app, state):
    now = datetime.now(app.ZONE)
    week = "%d-%d" % now.isocalendar()[:2]
    if now.weekday() != WEEKLY_DAY or now.hour < WEEKLY_HOUR or state.get("weekly") == week:
        return
    state["weekly"] = week
    end_of_week, since = now.timestamp(), now.timestamp() - 7 * 86400
    real = {ident.lower(): name for name, ident in app.whitelist()}
    played = {}
    for key, end in dict(app.HISTORY).items():
        name, start = key.rsplit("|", 1)
        if end == 0:  # the leave was never logged
            continue
        seconds = (end or end_of_week) - max(int(start), since)
        if seconds > 0:
            played[name] = played.get(name, 0) + seconds
    rows = [f"- {real.get(name.lower(), name)}: {app.duration(seconds)}"
            for name, seconds in sorted(played.items(), key=lambda p: -p[1])]
    found = app.backups()
    backup = (f"newest {app.moment(found[0][0])}, {app.size_text(found[0][1])}, {len(found)} kept"
              if found else "none")
    failed = state.get("failed_plugins") or []
    queue(state, "\n".join([
        "Weekly summary", *(rows or ["- nobody played"]),
        f"Backups: {backup}",
        f"Plugins not loaded: {', '.join(failed) if failed else 'none'}",
        f"Console relay: {'NOT working' if state.get('relay_down') else 'working'}",
    ]))


def run(app):
    store = app.HISTORY_FILE.with_name("notify.json")
    try:
        state = json.loads(store.read_text())
    except (OSError, ValueError):
        state = {}
    state.pop("relay_ok", None)  # time spent stopped is not relay silence
    checks = (
        lambda: check_server_log(app, state), lambda: check_plugins(app, state),
        lambda: check_relay(state), lambda: check_backups(app, state),
        lambda: weekly_summary(app, state), lambda: check_version(state),
    )
    while True:
        for check in checks:
            try:
                check()
            except Exception as error:  # one broken source must not silence the others
                print(f"alert check failed: {error!r}", flush=True)
        flush(state)
        try:
            temporary = store.with_suffix(".tmp")
            temporary.write_text(json.dumps(state))
            temporary.replace(store)
        except OSError as error:
            print(f"could not save alert state: {error!r}", flush=True)
        time.sleep(60)


def start(app):
    if WEBHOOK:
        threading.Thread(target=run, args=(app,), daemon=True).start()
