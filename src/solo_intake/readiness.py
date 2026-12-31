"""GET /readyz: does the API role reach this cell's tables? No sign-in, no details.

The pinned kit (1.0.11) has no readiness route yet; the kit's own one (``database_readiness: true``, 2.0.3) keeps out
of the way of this one, so both can live side by side until this cell moves to 2.x.
"""

from __future__ import annotations

import uuid

import psycopg
from cellkit.app import Context
from cellkit.auth import Principal
from fastapi import HTTPException, Response
from psycopg import sql

# Nobody: the probe reads no rows, and row security would show this workspace none.
NOBODY = Principal(
    actor=uuid.UUID(int=0),
    workspace=uuid.UUID(int=0),
    delegation=None,
    channel="probe",
    token="",
)


def register(ctx: Context) -> None:
    tables = [*(r.table for r in ctx.cell.resources), "x_posts", "x_sightings"]
    query = sql.SQL(" UNION ALL ").join(
        sql.SQL("(SELECT 1 FROM {} LIMIT 0)").format(
            sql.Identifier(ctx.cell.schema, table)
        )
        for table in dict.fromkeys(tables)
    )

    @ctx.app.get("/readyz", responses={503: {"description": "Database unavailable"}})
    def ready(response: Response) -> dict[str, str]:
        """It wakes a sleeping database: the uptime monitor stays on /health, only the weekly check asks this."""
        response.headers["Cache-Control"] = "no-store"
        try:
            with ctx.bound(NOBODY) as conn:
                conn.execute("SET LOCAL statement_timeout = '2s'")
                conn.execute(query)
        except (psycopg.Error, HTTPException, SystemExit):
            response.status_code = 503
            return {"status": "not_ready"}
        return {"status": "ready"}
