---
name: minecraft-plugins
description: Find, evaluate, add, update and remove plugins on the user's Minecraft servers, Cappelli Tipici and its twin Supsu (Paper, Java + Bedrock/console via Geyser/Floodgate), from research through deploy and verification. Use this whenever the user wants a new feature or behaviour on the Minecraft server ("I want players to...", "is there a plugin for..."), names or links a plugin to consider, asks to update, bump, replace, disable or remove a plugin, or asks whether plugins are ready for a new Minecraft version, even if they never say the word "plugin". For how to use an already installed plugin, use minecraft-howto instead.
---

# minecraft-plugins

**Two servers, always ask first.** Before researching or changing anything, ask which server it is for (AskUserQuestion: Cappelli, Supsu, or both), unless the user already named it in this conversation. Change only what was chosen: compose, `configure-plugins.sh`, `players-page/`, env examples, backup, deploy, verification.

| | Cappelli | Supsu |
|---|---|---|
| Directory and stack | `minecraft-server-cappelli-tipici` | `minecraft-server-supsu` |
| Server container | `minecraft-cappelli-tipici` | `minecraft-supsu` |
| Backup container | `mc-backup-cappelli-tipici` | `mc-backup-supsu` |
| Map forwarder | `mc-map-cappelli-tipici` | `mc-map-supsu` |

What is installed where is recorded in `minecraft-howto`: shared plugins in the table in its `SKILL.md`, one-server plugins in its `servers/cappelli.md` or `servers/supsu.md`. Keep them true after every change (a plugin that stops being shared moves out of the common table). The names below are Cappelli's; substitute from this table.

Manage the plugins of `minecraft-server-cappelli-tipici`. The compose file in that directory is the source of truth for what is installed.

## The rule that outranks everything

**Phones and consoles must still be able to join, with nothing installed on their side.** Friends play on Bedrock through Geyser and Floodgate and cannot add mods. A plugin that requires a client mod, a mandatory Java resource pack, or otherwise breaks or endangers the Bedrock join is **not added**, however good it is. Say so and offer an alternative.

It is acceptable for a feature to be invisible or unusable on Bedrock, as long as joining and playing still work; state that limit before the user decides. Give every candidate a Bedrock verdict with its evidence (plugin page, issue tracker, GeyserMC docs). Say which of three levels you have: **confirmed to work**, **server-side with no known join problem but the feature untested** (the usual result), or **breaks or endangers joining**. Search the issues of both `GeyserMC/Geyser` and the plugin's own repo.

## Which case is it

- **The user wants a functionality** -> research candidates, then discuss.
- **The user names or links plugins** -> research those (also beyond the given link: GitHub, Modrinth, Hangar, Spigot, official wiki), then discuss.
- **Update** or **remove** -> see those sections.

First check whether vanilla or an installed plugin already does it. If so, say that instead of adding one.

## Research

For each candidate establish:

- **Recommendation:** when you pick candidates yourself, at least two independent sources (forum or Reddit threads, hosting guides, comparison articles; not the author's own pages) must recommend it. Hosting guides count. If only weak sources turn up, say so instead of searching on and on.
- **Maintenance:** last release, open issues, archived repo. A small, finished plugin can be fine even if old. An old plugin with real complexity (touches entities, chunks, packets, items) that nobody maintains needs a closer look before it is proposed.
- **Version:** a build for the server's exact Minecraft version. Check the file list (`api.modrinth.com/v2/project/<slug>/version?game_versions=["<version>"]`), not the page title or a "tested versions" field.
- **Install route:** Modrinth slug (preferred), or a direct jar URL. Paid plugins (Spigot premium) cannot be downloaded automatically: say the price and offer a free alternative.
- **Dependencies:** itzg does not download them (economy bridges, libraries). It also downloads only the primary file of a project, so extra modules (like EssentialsXSpawn) need their own URL.
- **Official docs:** commands, permissions, config. These go into `minecraft-howto`.
- **Side effects:** see the traps below.

## Discuss before changing anything

Show a compact table: plugin, what it gives, version support, Bedrock verdict, your advice. Recommend skipping what is not worth it. Then ask (AskUserQuestion, or `grill-me` for bigger choices) about whatever changes behaviour: what normal players may do, timers and automatic actions, anything public on the internet, costs. Add only what the user agreed to.

## Traps found before

Check each of these for every new plugin.

- **Automatic behaviour out of the box.** ClearLagg-type plugins delete entities on a timer, Essentials gives newcomers a kit and broadcast, Multiverse forces gamemode and flight. Agree on each, then turn off what was not wanted.
- **Command takeover.** A plugin can register `/tp`, `/give`, `/gamemode` and so on over vanilla, and the LuckPerms `builder` group only holds vanilla permissions. Compare its command list with `RCON_CMDS_STARTUP` (Essentials needed `disabled-commands`).
- **Permissions, both directions.** Read the plugin's `plugin.yml` or permission page. Some plugins give non-ops nothing (grant through `RCON_CMDS_STARTUP` to group `default` or `builder`); others give everyone every command (ask which to keep, and set the rest to `false` the same way, which avoids the extra restart a config edit needs).
- **Config files appear only after the first start.** Settings are applied by `configure-plugins.sh`, so a new plugin needs a second restart of the server container. Test the edit against the plugin's real default file, and bump `config.revision`.
- **World names.** A plugin that groups or lists worlds must include `world`, `world_nether` and `world_the_end`; read its generated file after the deploy.
- **Web pages (maps, dashboards).** Never put the game container on `traefik-proxy` or a public network, because RCON listens there. Use a forwarder sidecar like `mc-map-cappelli-tipici`. Ask who may see it. Public means `traefik-public` (read `.claude/rules/core-infra-topology.md` and `traefik-public/README.md`), a password, and a DNS-only CNAME to `wg.<domain>` that the user adds in Cloudflare. Hostnames contain `cappelli` so the server is recognisable.
- **Secrets with `$`** (bcrypt hashes) get mangled by interpolation: store them base64 encoded.
- **First-time downloads and licences** (BlueMap fetches Mojang files and needs `accept-download`): tell the user what is being accepted.
- **Cost.** Say when something is heavy (map rendering used half the NAS CPU for over half an hour) and whether it is a one-off.

## Make the change

Compose edits go through the `docker-compose-architect` agent, as the repo's CLAUDE.md asks. Then keep every one of these in step, and tell the user if one does not apply:

1. `docker-compose.yml`: `MODRINTH_PROJECTS` or `PLUGINS`, permissions, settings in `configure-plugins.sh`, backup `EXCLUDES` for large rebuildable data.
2. `.env.example` of every stack that gained or lost a variable.
3. **Discord upgrade alert.** Modrinth plugins are picked up from `MODRINTH_PROJECTS` automatically. A URL-installed one must be added to `MC_EXTRA_PLUGINS`, and if it is not on Modrinth, `notify.py` needs its own check (see `citizens_supports`). Floodgate and Trash Geyser Doctor are left out on purpose. Verify with:
   `python3 -I .claude/skills/minecraft-plugins/scripts/check_coverage.py minecraft-server-cappelli-tipici/docker-compose.yml`
   A plugin that shows `NO` for the running version would block the alert for good: raise it with the user.
4. **Status page** (`players-page/`): the plugin list is read live, so change code only for a new link or join instruction, and bump `app.revision` when you do.
5. `.claude/skills/minecraft-howto/SKILL.md`: table row with the official guide, in `SKILL.md` if both servers run it, otherwise in that server's `servers/` file, the description's plugin list, the "last synced" date.
6. `.claude/rules/service-directory.md` and `traefik-public/README.md` for new hostnames; the project memory note of each changed server for anything not visible in the repo.

## Environment variables

Always end with an explicit statement per stack: variables **added, changed or removed**, or "none". Give ready-to-paste lines, and update the user's private copy under `/home/krit/momentary/portainer-env/<stack>/.env` when one exists (say when it does not).

## Deploy

Once the user has agreed on the plugins, go all the way without asking again:

1. Check who is online (`rcon-cli list`); warn before restarting under players.
2. Back up: `ssh nicol-nas 'docker exec mc-backup-cappelli-tipici backup now'`.
3. Commit, push `develop` and `main`.
4. Redeploy right away (Portainer also polls `main` every 5 minutes). Follow `.claude/rules/portainer-instance.md`: read the stack's full env first and send all of it back with `StackGitRedeploy`. A new external network means deploying the stack that creates it first; when removing one, redeploy the stack that uses it first. Redeploying `traefik-public` interrupts every public site for a moment: say so beforehand and check the other sites afterwards.
5. Restart the server container once if a new plugin needs its settings applied.

Leave `MC_MAINTENANCE` as you found it and remind the user if it is on.

## Verify

- `rcon-cli plugins` shows everything green, and the status page says all loaded.
- Server log: no `Could not load`, `Error occurred while enabling` or new exceptions; `configure-plugins` lines where expected.
- **Bedrock and console:** Geyser and Floodgate enabled, TCP 52714 open, the `mcxboxbroadcast` log updating its session, Trash Geyser Doctor's score. A classic RakNet ping times out on this Geyser setup, so it proves nothing.
- A new public page: refused without the password, opens with it, and the other public sites still answer.

Only the user can join from a real phone or console. Ask for that test, and list anything else you did not verify.

## Update

Modrinth plugins move to their latest build when the container is recreated; URL-pinned ones (GPFlags, EssentialsXSpawn, Citizens, Trash Geyser Doctor) move only when the URL changes. Keep EssentialsXSpawn on the same version as EssentialsX. Read the changelog for config or command changes, back up, then deploy and verify as above. For a Minecraft version upgrade, run the coverage script with the target version first.

## Remove

Say what will be lost (homes, money, claims, NPCs, map) and get a yes. Then:

- Remove it from the compose, and every trace: permissions, `configure-plugins.sh` section, sidecar, routes, env variables, hostname, docs, `minecraft-howto` row, alert entry. No leftovers.
- Removing a line from `RCON_CMDS_STARTUP` does not revoke a permission already granted: run the matching `lp ... unset`.
- itzg deletes jars that are no longer listed in `MODRINTH_PROJECTS` or `PLUGINS`; still check `data/plugins/` after the redeploy.
- Data folders stay. Some plugins also write outside `plugins/` (BlueMap: `data/bluemap/`). Keep them unless the user agrees to delete them, and if they are large, delete them before dropping their backup `EXCLUDES` entry.
- Removing a sidecar or web page leaves things behind: redeploy with `Prune: true`, delete files an init container generated (they can hold password hashes), remove the orphaned Docker network, free its subnet in the registry, and ask the user to delete the Cloudflare record.
- Changes to `configure-plugins.sh` need the `config.revision` bump here too.
- Check that nothing depended on it.
