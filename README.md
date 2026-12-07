# platform-intake-api
The Intake cell: its own API (Railway, serverless) and its own Neon
database, described by `cell.yaml` and served by the pinned [platform-cellkit](https://github.com/bookchaowalit/platform-cellkit)
package; this repository owns `cell.yaml` and its migrations. It
reuses empire-platform for identity, authorization, executions and audit over
HTTP with the caller's token.

| | |
|---|---|
| API | Railway project `platform-intake-api`, service `intake-api` (Serverless) |
| Data | Neon project `platform-intake-api`, database `intake` |
| Registry | solo-empire `repository-catalog/registries/online-systems.yaml` (`intake`) |

## API

Every resource has list, stats, get, get-by-legacy-id, create, patch and delete
(see `cellkit/app.py` in [platform-cellkit](https://github.com/bookchaowalit/platform-cellkit)). Permissions are `intake.<resource>:read|write|delete`.

| Path | Resource | Filters |
|---|---|---|
| `/v1/sources` | source | `source_key`, `status`, `domain`, `dataset`, `source_kind` |
| `/v1/intakes` | intake | `status`, `domain`, `dataset`, `source_id`, `intake_key`, `idempotency_key`, `lease_owner` |
| `/v1/intake-events` | intake-event | `intake_id`, `event_type` |
| `/v1/x-posts` | x-post | `post_id`, `author_handle` |
| `/v1/x-sightings` | x-sighting | `pull_id`, `post_id`, `requesting_chief`, `query_id`, `watch_type` |
| `/v1/x-watchlist` | x-watch | `requesting_chief`, `type`, `tag` |
| `/v1/x-query-plan` | x-query | `query_id`, `status`, `query_type` |

The X feed (source `x-feed`, pushed by the Grok Bot collector) adds batch and search routes under
`/v1/x-feed/` (`src/solo_intake/x_feed.py`): pulls, watchlist and query-plan upserts, search, top,
and the lake export rows and mark. Contract: [docs/x-feed-ingest.md](docs/x-feed-ingest.md);
change record: [specs/002-x-feed](specs/002-x-feed/spec.md).

`/v1/x-intel/` (`src/solo_intake/x_intel.py`, read-only): status, signals, domains, claims, analyses, digests, and
the collector's watchlist and query plan from the X lakehouse marts (data-lake-pipelines `x_lakehouse`, Supabase schema `x_intel`) for the owner's AIs,
through the read-only role `x_intel_reader`; rows naming a client are withheld. MCP tools `intake.x-intel.*`.
Change record: [specs/003-x-intel-read](specs/003-x-intel-read/spec.md); grants for the reader role:
[docs/x-intel-grants.md](docs/x-intel-grants.md). The bots stopped writing `/v1/x-watchlist` and
`/v1/x-query-plan` on 2026-11-16; read the collector config from `/v1/x-intel/watchlist` and `/v1/x-intel/query-plan`.

## Develop and operate

```bash
uv sync --frozen --all-extras          # Python 3.12 (.python-version): pgserver has no cp313 wheel yet
.venv/bin/pytest -q
.venv/bin/mypy . && uvx ruff@0.17.1 check . && uvx ruff@0.17.1 format --check .   # the same checks CI runs
NEON_API_KEY=... .venv/bin/intake-db provision
npm install && railway config apply   # service settings only; code deploys from GitHub (below)
railway scale --service intake-api asia-southeast1-eqsg3a=1 us-east4-eqdc4a=0   # next to Neon and the platform
```

Dependencies are locked in `uv.lock`; the image installs them with `uv sync --frozen`, so
production runs the versions CI tested. Change a dependency with `uv add`/`uv lock` and commit
the lock. Product scope and measures: [PRODUCT.md](PRODUCT.md); change records: `specs/`.

Events (ADR-0008 M5, migration `0003_event_outbox.sql`): a trigger on `intake.intakes` writes
`intake.intake.<status>` envelopes (reference fields only) to `intake.event_outbox` on every new intake
and status change; `.github/workflows/relay-outbox.yml` (jobs queue `intake-relay`, hourly at :53) runs
`intake-relay` as role `intake_relay` and publishes them to Kafka `data.ingest.v1`.

Deploys (CD, since 2026-10-18): `intake-api` is connected to this repository's `main` with
Railway's Wait for CI (`checkSuites`). A merge to `main` deploys only after the CI and security
checks pass; a failing check leaves production on the previous deployment. Roll back by
redeploying an earlier deployment in Railway. `railway up` is no longer used.

Railway variables: `SENTRY_DSN` (error reporting; unset = off, see
`cellkit/_sentry.py` in platform-cellkit), `INTAKE_DB_MODE=hosted`, `INTAKE_DB_URL_API`,
`INTAKE_JWT_PUBLIC_KEY_PEM`, `INTAKE_JWT_ISSUER`, `EMPIRE_PLATFORM_URL`,
`INTAKE_X_FEED_RETENTION_DAYS` (X post text kept in Neon after export; default 180),
`INTAKE_X_INTEL_DB_URL` (Supabase `x_intel_reader`, Infisical `/x-lakehouse` `X_INTEL_READER_DB_URL`),
`INTAKE_X_INTEL_WORKSPACE` (the owner workspace id) and `INTAKE_CLIENT_DENYLIST` (same list as the X digest);
without all three `/v1/x-intel/*` answers 503.
