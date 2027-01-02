# attic

A self-hosted [Nix binary cache](https://github.com/zhaofengli/attic) server. Postgres-backed
(not SQLite - see below).

---

## Configuration

`server.toml` is declared inline under `configs:` in `docker-compose.yml`; edit it there and
redeploy. Garbage collection runs every 12 hours with a default retention of 2 months.

- `api-endpoint` is intentionally unset, so no private hostname lands in git: `atticd` derives it
  from the request's `Host` header.
- The database URL and JWT signing secret come from env vars, so `[database]` and `[jwt]` stay empty.
- Changing `[chunking]` invalidates dedup for existing NARs until the cache warms back up.

---

## Why Postgres, not SQLite

`atticd` hardcodes `pragma journal_mode=WAL` and a large `mmap_size` for every SQLite
connection, with no config option to disable it. On some host filesystems this makes SQLite's
WAL shared-memory file intermittently fail to `mmap()`, surfacing as
`SQLITE_IOERR_SHMMAP` (`disk I/O error`, SQLite result code 6410) and 500s on push/pull.
Postgres sidesteps this class of failure entirely, and it's what attic's own
`config-template.toml` recommends for production use anyway.

---

## Database dumps

`atticd-db-dump` writes `${DOCKER_CONFIG_DIR}/attic/dumps/atticd.dump` every day at 01:15
(`TZ`), and once at start if no dump exists. Only the latest dump is kept; history is the job
of whatever backs up that directory. Back up the dump: a file copy of the live `pgdata` may
not restore. A failed run keeps the previous dump, and the container turns unhealthy when the
dump is older than 26 hours.

**Before the first deploy**, create the directory on the host, owned by `PUID`:

```bash
sudo mkdir -p <DOCKER_CONFIG_DIR>/attic/dumps
sudo chown <PUID>:<PGID> <DOCKER_CONFIG_DIR>/attic/dumps
```

### Restore

Put the dump to restore in that directory as `restore.dump`, readable by `PUID`. The
different name keeps the scheduled run from overwriting it. Then:

```bash
docker stop atticd
docker exec atticd-db-dump pg_restore -h atticd-db -U atticd -d atticd \
  --clean --if-exists --single-transaction /dumps/restore.dump
docker start atticd
```

This also works on a fresh, empty `pgdata`. The dump holds only the database; the cached NARs
live in `${DOCKER_DATA_DIR}/attic/storage` and need their own backup.
