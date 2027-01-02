---
name: minecraft-howto
description: Answer "how do I do X" questions for the user's Minecraft servers, Cappelli Tipici and its twin Supsu (Paper 26.3, Java + Bedrock/console via Geyser/Floodgate). Routes the question to the right installed plugin (WorldEdit/FAWE, VoxelSniper, GriefPrevention, GPFlags, CoreProtect, LuckPerms, PvPControl, ViaVersion, Geyser, Floodgate, EssentialsX, EconomyShopGUI, BlueMap, Multiverse (and Multiverse-Inventories), Citizens, LetMeDespawn, ClearLaggEnhanced) or to vanilla, and answers from the live guide, never from memory. Use this whenever the user asks how to build, edit, copy, undo, claim, protect, flag, roll back, grant permissions, toggle PvP, stop mob spawning, fix a Bedrock or console join problem, or run any in-game or console command on the Minecraft server, even if they never name a plugin.
---

# minecraft-howto

The user asks how to do something on the Minecraft server. Your job is to find the right tool, read its current guide, and give a command that actually works for their situation. A command that "probably works" is worse than a question: a wrong WorldEdit or rollback command can damage the world, so ask when a detail is missing.

## First: which server

**Ask which server the user is currently playing on** (AskUserQuestion: Cappelli, Supsu, or both) before answering, unless they already said so in this conversation. Then read that server's file, [servers/cappelli.md](servers/cappelli.md) or [servers/supsu.md](servers/supsu.md), and answer with the common content below plus that file. Do not read the other one unless the user asks about both. Keep the answer for the rest of the session and say which server you are answering for; ask again if something suggests they switched.

## Workflow

1. **Load the plugin inventory.** Read `MODRINTH_PROJECTS` and `PLUGINS` in the chosen server's `docker-compose.yml` (directory in its `servers/` file; if you can't find it, ask the user where it is). Compare against the table below plus the one in that server's file. If they differ, tell the user and ask permission before editing this skill.
2. **Route the question** to one of four outcomes:
   - **An installed plugin covers it** -> step 3.
   - **The user named a plugin** -> confirm it is the right one for the task. If it is, continue. If not, say so, name the right one, and continue with that.
   - **Vanilla covers it** -> say so plainly, then help. Still verify online (step 3 rules apply with the Minecraft wiki or official docs), since commands change between versions and differ between Java and Bedrock.
   - **Nothing covers it** -> step 6.
3. **Fetch the guide, every session.** Once you know which plugin is needed, fetch its guide from the table (WebFetch, or the `web-fetch` agent) before answering. Memory goes stale, plugins change syntax, and this server runs Paper 26.3, which is newer than most guides. If the fetch fails, or the guide targets a different version than 26.3, stop and tell the user. Do not fall back to memory. One fetch per guide per session is enough.
4. **Check you have enough to answer.** Missing details are the main way this skill goes wrong. Ask (AskUserQuestion) before giving commands when any of these matter and are not already stated: coordinates or a selection, target player, which claim, what block or pattern, who the command is for (default: `nicolkrit99`, op, Java on PC; otherwise a LuckPerms `builder` or a normal player), and Java vs Bedrock for anyone other than the owner (Bedrock chat handles `//` commands differently and Floodgate names carry a `.` prefix). Never invent coordinates, player names or UUIDs.

   **Tell the user how to get each missing answer**, not only what you need. Where an in-game or console command returns it, name that command. Verify the command in the plugin's guide first, as in step 3. Examples: your position with `/data get entity @s Pos` (Java); a WorldEdit selection with `//pos1`, `//pos2`, `//size`, `//sel`; a player's UUID or groups with `/lp user <name> info`; who owns the claim you stand in with `/claiminfo`; a block's history with `/co inspect`; what is installed with `/plugins`; a Bedrock player's Floodgate name from the console join line or `/floodgate`.

   **The user has no function-key row (no F1 to F12).** Never tell them to press an F-key (F3 debug screen, F1 hide HUD, F2 screenshot, F5 camera, F11 fullscreen, and so on). Use a command or in-game setting instead, e.g. `/data get entity @s Pos` for coordinates. If a key has no alternative, check the current Minecraft docs for the options (Controls settings rebind, an Fn-key combo, or a command) and walk the user through remapping it. Say plainly when a key cannot be rebound, and do not assume it can.

   **Ask for a screenshot only when it saves real guesswork**, for example a build whose layout, shape or surroundings decide the command, a visible error or an odd client behavior, or a claim border. Skip it when text, coordinates or a command output answers the question. Say what the screenshot should show (e.g. "the pool from above, plus the output of the position command"). If the user sends a screenshot unprompted, use it.
5. **Answer** in English, as: the exact command(s), a one-line why, and the undo step (`//undo`, `/co rollback ...`, `/lp ... unset`, whatever reverses it). Give commands only; run them through RCON only if the user explicitly asks you to. For read-only inspection of the live server (plugins folder, configs, logs) `ssh nicol-nas` is allowed. The Portainer MCP is not available in this repo's sessions, so do not rely on it.
6. **Nothing installed or vanilla fits.** Stop and ask whether the user wants you to look at options. If yes, switch to the `minecraft-plugins` skill, which covers research, discussion and installation. Every option must be server-side or otherwise leave Bedrock, console and phone clients able to join. It is fine if those clients cannot use the feature; it is not fine if they can no longer log in. Give a Bedrock/console compatibility verdict per option, with the evidence.

## Installed plugins and guides

Plugins both servers run. Those on one server only are in its `servers/` file. Last synced with the composes on 2027-01-02; the compose files are the source of truth.

| Plugin | Guide | Typical use |
|---|---|---|
| LuckPerms | https://luckperms.net/wiki/Command-Usage | permissions, groups (`builder`) |
| GriefPrevention | https://docs.griefprevention.com/ | claims, trust, subclaims |
| GPFlags | https://modrinth.com/plugin/gpflags | per-claim flags (mob spawning, PvP, explosions) |
| CoreProtect | https://docs.coreprotect.net/commands/ | inspect, rollback, restore |
| FastAsyncWorldEdit | https://intellectualsites.gitbook.io/fastasyncworldedit/ and https://worldedit.enginehub.org/en/latest/commands/ | selections, `//set`, `//replace`, `//stack`, `//undo` |
| FastAsyncVoxelSniper | https://intellectualsites.github.io/fastasyncvoxelsniper-documentation/ | brushes (`/b`, `/v`) |
| WorldEditDisplay | https://modrinth.com/plugin/worldeditdisplay | selection outlines (`/wedisplay`) |
| PvPControl | https://modrinth.com/plugin/pvpcontrol | per-player PvP (`/pvp`) |
| ViaVersion | https://docs.viaversion.com/ | newer/older Java client versions |
| Geyser | https://wiki.geysermc.org/geyser/commands/ | Bedrock bridge |
| Floodgate | https://wiki.geysermc.org/floodgate/commands/ | Bedrock accounts without Java login |
| Trash Geyser Doctor | https://modrinth.com/plugin/trash-geyser-doctor | `/tgd scan` crossplay diagnostics |
| PacketEvents | none | library for WorldEditDisplay, no commands |
| EssentialsX (+ EssentialsXSpawn) | https://essentialsx.net/wiki/Home.html | homes, spawn, `/tpa`, `/msg`, money (`/balance`, `/pay`); its `tp`, `give`, `gamemode`, `time`, `weather`, `kill`, `clear`, `enchant`, `xp` are disabled so vanilla ones apply |
| VaultUnlocked | none | economy/permission library, no commands |
| EconomyShopGUI | https://wiki.gpplugins.com/economyshopgui/basics/commands.md | server shop (`/shop`, `/sell`), open to everyone |
| BlueMap | https://bluemap.bluecolored.de/wiki/getting-started/Commands.html | web map with live players, `/bluemap` |
| Multiverse-Core | https://mvplugins.org/core/ | extra worlds (`/mv`); installed, no second world configured |
| Multiverse-Inventories | https://mvplugins.org/inventories/ | separate inventories per world group (`/mvinv`); the `default` group shares everything across world, nether and end, a new world is separate unless added to it |
| LetMeDespawn (`lmd`) | https://modrinth.com/plugin/lmd | lets mobs that picked up items despawn |
| Citizens | https://wiki.citizensnpcs.co/Commands | NPCs (`/npc`); installed, nothing configured |
| ClearLaggEnhanced | https://busybeedev.net/docs/clearlaggenhanced/intro | manual entity clearing only (`/lagg clear`); no timer or limits |

## Server facts (both servers)

Paper 26.3 (itzg image), one world shared by Java and Bedrock. The main user of this skill is `nicolkrit99` (the owner), who plays on PC with the Java client, so default to Java commands and keys for them and ask about Java vs Bedrock only when the command is for another player. Only `nicolkrit99` is op; builders get the LuckPerms `builder` group, not op. `configure-plugins.sh` in the stack directory resets some Essentials, Multiverse, ClearLaggEnhanced and BlueMap settings on every start, so change those there. Bedrock and console players join through Geyser/Floodgate. See the project memory notes `project-minecraft-cappelli-tipici` and `project-minecraft-supsu` for ports and procedures.
