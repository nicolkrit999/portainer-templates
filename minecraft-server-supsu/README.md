# minecraft-server-supsu

Second Minecraft server (Paper, Java + Bedrock/console through Geyser and Floodgate), a twin of `minecraft-server-cappelli-tipici`: same images, plugins, settings, maintenance switch, backups, status page, web map and Discord alerts. Plugin and behaviour changes go to both stacks.

## What differs from Cappelli Tipici

| | Supsu |
|---|---|
| Portainer stack | `minecraft-server-supsu`, tracks `main` |
| Java | TCP 52715 |
| Bedrock | TCP + UDP 52716 |
| Backend subnet | `172.16.110.16/28` |
| Map network (`traefik-public`) | `public-mc-supsu-map`, `172.16.111.16/28` |
| Status page (tailnet only) | `mc-supsu.<DOMAIN>` |
| Web map | `mc-supsu-mappa.<DOMAIN>`, public login user `supsu` |
| Console relay | its own alt Microsoft account (`MC_CONSOLE_FRIEND` is its gamertag) |
| Players | the owner and two builders |

## Joining

- Java: `mc-supsu.<DOMAIN>` (SRV record, no port). On the home LAN or tailnet the name resolves internally, so use the NAS address with port 52715.
- Bedrock (phone, Windows): `mc-supsu.<DOMAIN>`, port 52716.
- Consoles: add the alt account's gamertag as an Xbox friend and join from the friends list.

## Outside the repo

- DNS (DNS-only): CNAME `mc-supsu` and `mc-supsu-mappa` to `wg.<DOMAIN>`; SRV `_minecraft._tcp.mc-supsu` to port 52715.
- Router: forwards for 52715/tcp and 52716/tcp+udp to the NAS.
- `traefik-public` env: `MC_MAP_SUPSU_SUBDOMAIN`, `MC_MAP_SUPSU_BASIC_AUTH_B64`.
- Server up/down alerts belong to Uptime Kuma, not to this stack.

## Deploying from scratch

1. Set the two `MC_MAP_SUPSU_*` variables on `traefik-public` and deploy it first (it creates the map network).
2. Create the stack from git with the variables in `.env.example`. The init job creates and permissions every data folder.
3. The stack ID is only known after creation: set `PORTAINER_STACK_ID` to it and redeploy. Until then the status page restarts in a loop. Delete the stray `portainer/compose/<placeholder>` folder this leaves.
4. Sign the alt account in with the code from the `mcxboxbroadcast-supsu` logs.
5. Restart `mcxboxbroadcast-supsu` once so it reads the patched `config.yml`.

## Everyday changes

- **Add a player:** one `MC_WL_FIRSTNAME_LASTNAME` variable (Java username or Floodgate ID), then add it to `WHITELIST` and to the `mc-players-supsu` environment in the compose, and to `.env.example`.
- **Make a builder:** add `lp user ${MC_WL_...} parent add builder` to `RCON_CMDS_STARTUP`.
- **Maintenance:** set `MC_MAINTENANCE=true` (and `MC_MAINTENANCE_PLAYERS`), redeploy; `false` reopens.
- **Redeploying:** always resend the stack's full environment (see `.claude/rules/portainer-instance.md`).
- After editing `app.py` or `notify.py` bump the `app.revision` label; after `configure-plugins.sh`, `config.revision`.
