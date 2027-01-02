# Supsu only

Read this file when the user is playing on Supsu. Everything shared by both servers is in `../SKILL.md`.

| | |
|---|---|
| Directory and Portainer stack | `minecraft-server-supsu` |
| Containers | `minecraft-supsu`, `mc-backup-supsu`, `mc-players-supsu`, `mc-map-supsu`, `mcxboxbroadcast-supsu` |
| Data on the NAS | `/volume2/docker/minecraft-server-supsu/data` |
| Java / Bedrock port | 52715 / 52716 |
| Status page / map | `mc-supsu.<DOMAIN>` / `mc-supsu-mappa.<DOMAIN>` |
| Console friend | `MC_CONSOLE_FRIEND` in the stack env (also in the memory note) |
| Players and builders | `WHITELIST` and `RCON_CMDS_STARTUP` in the directory's `docker-compose.yml` |
| Memory note | `project-minecraft-supsu` |

## Plugins only on Supsu

| Plugin | Guide | Typical use |
|---|---|---|
| none yet | | |

## Facts only about Supsu

- nothing yet
