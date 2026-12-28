#!/usr/bin/env python3
"""Which plugins does the Discord upgrade alert check, and do they list a Minecraft version?

Usage: python3 -I check_coverage.py <path/to/docker-compose.yml> [version]
Without a version, the one the compose file runs is used. Read-only.
"""
import json
import re
import sys
import urllib.error
import urllib.request

# Left out of the alert on purpose: Floodgate is downloaded at its latest build on every start,
# and Trash Geyser Doctor is a diagnostic tool whose listing would block the alert forever.
IGNORED = ("floodgate", "trashgeyserdoctor")


def get(url):
    request = urllib.request.Request(url, headers={"User-Agent": "mc-plugin-check"})
    with urllib.request.urlopen(request, timeout=20) as reply:
        return json.load(reply)


def on_modrinth(project, version):
    builds = get(f"https://api.modrinth.com/v2/project/{project}/version")
    return any(version in b["game_versions"] and set(b["loaders"]) & {"paper", "spigot", "bukkit"}
               for b in builds)


def citizens(version):
    major, minor = (version.split(".") + ["0"])[:2]
    try:
        get(f"https://api.github.com/repos/CitizensDev/Citizens2/contents/v{major}_{minor}_R1")
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return False
        raise
    return True


def main():
    text = open(sys.argv[1]).read()

    def value(pattern):
        match = re.search(pattern, text, re.M)
        return match[1] if match else ""

    version = sys.argv[2] if len(sys.argv) > 2 else value(r'^\s*VERSION: .*?"([\d.]+)"')
    listed = [p.split(":")[0] for p in value(r'MODRINTH_PROJECTS: .*?"([^"]*)"').split(",") if p]
    extra = [p for p in value(r'MC_EXTRA_PLUGINS: "([^"]*)"').split(",") if p]
    urls = [u for u in value(r'^\s*PLUGINS: "([^"]*)"').split(",") if u]

    print(f"Minecraft {version}\n\nChecked by the alert:")
    for project in listed + extra:
        try:
            ok = citizens(version) if project == "citizens" else on_modrinth(project, version)
            print(f"  {'yes' if ok else 'NO '}  {project}")
        except Exception as error:  # report and carry on, so one bad slug does not hide the rest
            print(f"  ??   {project}: {error}")

    print("\nPinned by URL (confirm each is covered above, and bump the pin when upgrading):")
    for url in urls:
        plain = re.sub(r"[^a-z]", "", url.lower())
        note = " (ignored on purpose)" if any(name in plain for name in IGNORED) else ""
        print(f"  {url}{note}")


if __name__ == "__main__":
    main()
