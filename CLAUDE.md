# CLAUDE.md

A collection of Docker Compose files for self-hosted services deployed via Portainer with git-based stack management. There are no build steps, tests, or package managers.

## Compose work

For any task involving creating or modifying compose files, use the `docker-compose-architect` subagent. Invoke it via the Agent tool with `subagent_type: "docker-compose-architect"`.

## Subagents & delegation

Full roster and orchestration notes: `.claude/agents/README.md`. Delegate by trigger:

- **Creating / modifying / reviewing a compose file** → `docker-compose-architect` (the anchor agent; writes files).
- **Adding a *new* service** → `service-researcher` first (compiles a compact image/env/volume/port/healthcheck spec via web research), then hand that spec to `docker-compose-architect`.
- **"Audit / security-check my composes"** → `compose-security-auditor` (read-only: secrets, exposed ports, privileged, unpinned images, default-volume leaks).
- **"Are my composes consistent / following conventions?"** → `compose-consistency-linter` (read-only: TZ, restart, no `version:`, quoting, volume pools, hostname, the two Traefik routers).

Repeatable multi-step workflows are repo skills in `.claude/skills/`: `adding-compose-services`, `minecraft-plugins`, `auditing-compose-repo`, `migrating-portainer-stacks`, `syncing-icorsi-copies`.

The three read-only agents fan out across the ~95 service dirs in their own context and return only a compact report - use them to keep large scans and web research out of the main token budget.

**Orchestration:** Research → Plan → Implement → Review → Verify. Pass each subagent the objective (the *why*), not just a bare query. Evaluate each return and iterate at most 3 cycles; reviewers never edit - they hand findings back to the architect to apply.

**Long multi-agent jobs** (e.g. the public-access rollout) keep their findings in files, not in prompts: see `.claude/rules/working-notes.md`. Brief subagents with the paths to read; they append findings there and reply in about 15 lines.

## Shared conventions (`.claude/rules/`)

The canonical compose conventions live in `.claude/rules/` and are referenced by every agent: `secrets.md` (no hardcoded secrets, use `${VAR}`), `networking.md` (`<svc>.${DOMAIN}` hostnames, the two Traefik routers (private: `<svc>-private` for new stacks, plain `<svc>` in 63 older ones, keep the existing name; tailnet: always `<svc>-tailnet`) with bare `tls`, per-stack backend networks, making a service public), `volumes.md` (`${VOLUME_CONFIG}` fast/SSD-class vs `${VOLUME_DATA}` bulk/HDD-class bind-mounts - parameterized, real paths in .env), `conventions.md` (2-space indent, no `version:`, quote-all-env incl. PUID/PGID, `TZ: "${TZ}"`, `${ADMIN_USER}`/`${PUID}`/`${PGID}`), `portainer-instance.md` (instance-specific operational rules - Portainer MCP tools and migration workflow), `core-infra-topology.md` (read before touching traefik, traefik-public, the forwarders, macvlan-host-shim, tailscale or either dnsmasq), `service-directory.md` (every service: hostname, routers, deployed or not, published host ports). Current access model: three paths only - LAN (`dnsmasq` → private forwarder → Traefik entrypoint 3), tailnet (`dnsmasq-tailnet` → tailnet-admin gateway → entrypoint 7), public (`traefik-public`, a short hostname list). No Cloudflare Tunnel, no family/guest/friends tiers, one wildcard certificate, wildcard-only DNS (no per-service DNS or certificate step). A non-blocking PostToolUse hook (`.claude/hooks/validate-compose.sh`) warns on `version:`, unquoted env values, and hardcoded-secret patterns when a `docker-compose.yml` is edited.

## Known gotchas (`.claude/rules/gotchas/`)

Non-obvious pitfalls discovered the hard way. Each is a one-liner here so a
session only pays to read the full writeup when it's actually relevant:

- **macvlan networking** → `gotchas/macvlan-parent-bridge0.md` - any macvlan `parent`/`LAN_INTERFACE` on this NAS must be `bridge0`, not `eth0` (Virtual Network Bridging enslaves the physical NIC underneath it).
- **`icorsi-sync` redeploys** → `gotchas/icorsi-sync-stackgitredeploy-endpoint.md` - pass `endpointId: 3` explicitly on `StackGitRedeploy` for this one stack (it once 404'd without it).
- **CPU scheduling priority pattern** → `gotchas/cpu-priority-tuning.md` - the `cpu_shares`/`cpus` convention from the 2026-09-07 repo-wide pass, plus its rollback tag (`v4.0.9-pre-performance-tweaks`).
- **Jellyfin `LibraryMonitor` permission errors** → `gotchas/jellyfin-librarymonitor-quirk.md` - a specific folder's cosmetic watcher error was chased to exhaustion and is a confirmed dead end; don't re-diagnose it without new evidence.
- **Relative bind mounts under Portainer** → `gotchas/portainer-relative-bind-mounts.md` - a `./file` bind mount in a git stack resolves inside Portainer's container, so the NAS daemon creates an EMPTY DIRECTORY and the app silently runs without its config (broke PrivateBin 2026-11-03); mount from `${DOCKER_CONFIG_DIR}/portainer/compose/${PORTAINER_STACK_ID}/<dir>/<file>` instead. Repo-wide scan found no other affected stack.

## Token optimization (RTK)

RTK is installed and a Claude Code hook auto-rewrites Bash tool calls - `git status` becomes `rtk git status` transparently. This covers all git and `docker`/`docker compose` commands.

**The hook does not cover built-in tools.** `Read`, `Grep`, and `Glob` bypass RTK entirely. Always prefer shell equivalents via Bash so RTK can intercept and filter the output:

- `cat`/`head` instead of `Read`
- `grep`/`rg` instead of `Grep`
- `find` instead of `Glob`

This applies to all file reading and searching in this repo.
