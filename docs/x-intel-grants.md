# Grants for `x_intel_reader` (Supabase, schema `x_intel`)

`/v1/x-intel/*` reads the X lakehouse through the login role `x_intel_reader` (SPEC-003 X6). The role has SELECT on
the relations below and nothing else: no INSERT, UPDATE, DELETE or EXECUTE, and `default_transaction_read_only = on`.

| Since | Relations | Route |
|---|---|---|
| 1.0 (2026-11-10) | `mart_x_signal_priority`, `mart_x_domain_hourly`, `mart_claims_queue`, `claims`, `x_analyses`, `digest_log` | status, signals, domains, claims, analyses, digests, freshness |
| 1.1 (2026-12-08) | `x_watchlist`, `watchlist_row_map`, `x_query_plan` | watchlist, query-plan |

## Apply 1.1 (owner runs it once, before deploying the 1.1 code)

Run as the schema owner in the Supabase SQL editor (project of the X lakehouse) or with `psql` and the admin URL
from Infisical `/x-lakehouse`. It only adds SELECT on three tables; nothing is dropped or changed.

```sql
grant select on x_intel.x_watchlist, x_intel.watchlist_row_map, x_intel.x_query_plan to x_intel_reader;
```

Check (expect three rows with `SELECT`):

```sql
select table_name, privilege_type from information_schema.role_table_grants
where grantee = 'x_intel_reader' and table_schema = 'x_intel'
  and table_name in ('x_watchlist', 'watchlist_row_map', 'x_query_plan');
```

Undo: `revoke select on x_intel.x_watchlist, x_intel.watchlist_row_map, x_intel.x_query_plan from x_intel_reader;`

Without the grant the two new routes answer `503 {"error": "unavailable"}` (permission denied); every 1.0 route is
unaffected. The x-lakehouse DDL (`inbox._grants`, data-lake-pipelines) only grants to `postgres` and revokes from
`anon` and `authenticated`, so a cron run does not remove this grant.
