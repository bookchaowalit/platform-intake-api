"""The X intel read API (SPEC-003) against the throwaway cluster: a fake ``x_intel`` schema with the six relations
the API reads (plus the collector's watchlist and query plan), a read-only ``x_intel_reader`` role granted exactly as in production, and the fake platform.
Every row is clearly fake test data."""

import uuid
from typing import Any

import pytest
from cellkit.db import PORT

from solo_intake import x_intel

READER = "x_intel_reader"
OWNER_WS = uuid.UUID("00000000-0000-4000-8000-00000000000a")
DENY = "Acme Corp\n# comment\nGlobex"

SCHEMA = f"""
DROP SCHEMA IF EXISTS x_intel CASCADE;
CREATE SCHEMA x_intel;
CREATE TABLE x_intel.mart_x_signal_priority (
  post_id text, collected_at timestamptz, collected_ict timestamp, domain text, topic text, category text,
  signal_type text, alert_tier text, route text, cred_tier text, content_label text, opportunity_score bigint,
  verification_status text, suggested_action text, author_handle text, post_url text, post_text text,
  likes bigint, reposts bigint, views bigint, priority numeric);
CREATE TABLE x_intel.mart_x_domain_hourly (hour_ict timestamp, domain text, signals bigint, alerts bigint,
  urgent bigint, opportunities bigint, strong_sources bigint, avg_score numeric);
CREATE TABLE x_intel.claims (claim_id text, claim text, verification_status text, queue_state text,
  priority double precision, next_check timestamptz, last_checked timestamptz, first_seen_link text, checked_by text,
  updated_at timestamptz DEFAULT now());
CREATE VIEW x_intel.mart_claims_queue AS SELECT claim_id, claim, verification_status, queue_state, priority, next_check,
  last_checked, first_seen_link, checked_by FROM x_intel.claims WHERE queue_state = 'open';
CREATE TABLE x_intel.x_analyses (report_week text, analysis text, rank bigint, item text, post_id text, link text,
  topic text, book_domain text, geo text, value text, value_kind text, source_tier text, metric text, note text,
  updated_at timestamptz DEFAULT now());
CREATE TABLE x_intel.digest_log (digest_id text, kind text, window_start timestamptz, window_end timestamptz,
  status text, signals int, sent_messages int, cost_usd numeric, error text, updated_at timestamptz,
  tokens_in int, tokens_out int);
CREATE TABLE x_intel.x_watchlist (requesting_chief text, type text, value text, purpose text, added_date date,
  last_used date, tag text, PRIMARY KEY (requesting_chief, type, value));
CREATE TABLE x_intel.watchlist_row_map (requesting_chief text, type text, value text, row_no int);
CREATE TABLE x_intel.x_query_plan (query_id text PRIMARY KEY, query text, requesting_chiefs text, tags text,
  watchlist_rows text, priority text, last_since_id text, last_run_at timestamptz, runs int, calls_total int,
  posts_total int, new_posts_last int, avg_yield double precision, status text, calls_last_run int, yield_last6 text,
  query_type text, lang_filter text, result_cap text, author_caps text, run_slot text, endpoint text, plan_ref text,
  max_pages text);
CREATE TABLE x_intel.secret_stuff (x text);
DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{READER}') THEN
  CREATE ROLE {READER} LOGIN; END IF; END $$;
GRANT USAGE ON SCHEMA x_intel TO {READER};
GRANT SELECT ON x_intel.mart_x_signal_priority, x_intel.mart_x_domain_hourly, x_intel.mart_claims_queue,
  x_intel.claims, x_intel.x_analyses, x_intel.digest_log TO {READER};
GRANT SELECT ON x_intel.x_watchlist, x_intel.watchlist_row_map, x_intel.x_query_plan TO {READER};
"""


def sig(pid: str, hours_ago: float, **kw: Any) -> dict[str, Any]:
    row = {
        "post_id": pid,
        "domain": "D2 Economy & Money",
        "alert_tier": "none",
        "signal_type": "News",
        "opportunity_score": 1,
        "post_text": f"TEST DATA {pid}",
        "post_url": f"https://x.com/test/status/{pid}",
        "author_handle": "test_user",
        "priority": 10,
        "hours_ago": hours_ago,
    }
    row.update(kw)
    return row


SIGNALS = [
    sig("1", 1, alert_tier="urgent_candidate", priority=2050, domain="D5 Technology"),
    sig("2", 2, alert_tier="digest", priority=1080, opportunity_score=4),
    sig("3", 3, post_text="TEST DATA deal with ACME corp", priority=3000),
    sig("4", 30, priority=5000),  # older than the default 24 h
    sig("5", 0.5, post_text="TEST DATA " + "x" * 1500, priority=5),
    sig("6", 4, post_text="TEST DATA 100%_literal", priority=6),
]


@pytest.fixture
def lake(harness):
    with harness.cluster.connect("postgres", autocommit=True) as conn:
        conn.execute(SCHEMA)
        for s in SIGNALS:
            conn.execute(
                "INSERT INTO x_intel.mart_x_signal_priority (post_id, collected_at, domain, alert_tier, signal_type,"
                " opportunity_score, post_text, post_url, author_handle, priority) VALUES"
                " (%s, now() - make_interval(secs => %s), %s, %s, %s, %s, %s, %s, %s, %s)",
                (
                    s["post_id"],
                    s["hours_ago"] * 3600,
                    s["domain"],
                    s["alert_tier"],
                    s["signal_type"],
                    s["opportunity_score"],
                    s["post_text"],
                    s["post_url"],
                    s["author_handle"],
                    s["priority"],
                ),
            )
        conn.execute(
            "INSERT INTO x_intel.mart_x_domain_hourly VALUES"
            " ((now() AT TIME ZONE 'Asia/Bangkok') - interval '1 hour', 'D2 Economy & Money', 5, 2, 0, 1, 1, 1),"
            " ((now() AT TIME ZONE 'Asia/Bangkok') - interval '2 hour', 'D2 Economy & Money', 3, 0, 0, 0, 0, 1),"
            " ((now() AT TIME ZONE 'Asia/Bangkok') - interval '3 hour', 'Globex watch', 2, 0, 0, 0, 0, 1),"
            " ((now() AT TIME ZONE 'Asia/Bangkok') - interval '20 day', 'D1 World & Politics', 9, 0, 0, 0, 0, 1)"
        )
        conn.execute(
            "INSERT INTO x_intel.claims VALUES ('c1', 'TEST rates fall', 'unverified', 'open', 1, now(), null,"
            " 'https://example.com/c1', null), ('c2', 'TEST Globex merger', null, 'open', 2, null, null, null, null),"
            " ('c3', 'TEST old claim', 'true', 'closed', 3, null, now(), null, 'chief-data')"
        )
        conn.execute(
            "INSERT INTO x_intel.x_analyses (report_week, analysis, rank, item) VALUES"
            " ('2026-W44', 'top_topics', 1, 'old'), ('2026-W45', 'top_topics', 1, 'TEST ai agents'),"
            " ('2026-W45', 'top_topics', 2, 'TEST acme corp deal')"
        )
        conn.execute(
            "INSERT INTO x_intel.digest_log (digest_id, kind, window_end, status, signals, cost_usd, updated_at)"
            " VALUES ('midday:2026-11-10', 'midday', now(), 'sent', 189, 0.0012, now()),"
            " ('morning:2026-11-10', 'morning', now() - interval '8 hour', 'sent', 522, 0.0011, now()),"
            " ('daily:2026-11-09', 'daily', now() - interval '20 hour', 'sent', 792, 0.0012, now())"
        )
        conn.execute(
            "INSERT INTO x_intel.x_watchlist VALUES"
            " ('Chief Data', 'account', 'test_news', 'TEST breaking news', '2026-11-01', '2026-12-07', 'news'),"
            " ('Chief Data', 'keyword', 'TEST ai agents', 'TEST trend', '2026-11-02', null, 'ai'),"
            " ('Chief Sales', 'account', 'test_globex', 'TEST client watch', '2026-11-03', null, 'client'),"
            " ('Chief Sales', 'hashtag', '#testdeals', 'TEST deals', '2026-11-04', null, 'sales')"
        )
        conn.execute(
            "INSERT INTO x_intel.watchlist_row_map VALUES ('Chief Data', 'keyword', 'TEST ai agents', 2),"
            " ('Chief Data', 'account', 'test_news', 3), ('Chief Sales', 'account', 'test_globex', 4)"
        )
        conn.execute(
            "INSERT INTO x_intel.x_query_plan (query_id, query, requesting_chiefs, priority, last_since_id, status,"
            " runs, avg_yield, last_run_at) VALUES"
            " ('Q2', 'TEST ai agents lang:th', 'Chief Data', '1', '1999', 'active', 4, 2.5, now()),"
            " ('Q1', 'TEST news from:test_news', 'Chief Data', '2', '1888', 'paused', 1, 0.5, null),"
            " ('Q3', 'TEST acme corp pricing', 'Chief Sales', '3', null, 'active', 0, null, null)"
        )
    return f"host={harness.cluster.socket_dir} port={PORT} user={READER} dbname={harness.cluster.names.database}"


@pytest.fixture
def env(monkeypatch, lake):
    monkeypatch.setenv(x_intel.DB_ENV, lake)
    monkeypatch.setenv(x_intel.WORKSPACE_ENV, str(OWNER_WS))
    monkeypatch.setenv(x_intel.DENYLIST_ENV, DENY)


def mint(
    harness: Any, platform: Any, ws: uuid.UUID, scopes: set[str]
) -> dict[str, str]:
    actor = uuid.uuid4()
    platform.grants[actor] = set(scopes)
    return harness.token(actor, ws)


@pytest.fixture
def owner_x(harness, platform):
    return mint(harness, platform, OWNER_WS, {"intake.x-post:read"})


@pytest.fixture
def api(env, harness, platform):
    return harness.client(platform)


def get(api, headers, path, **params):
    return api.get(f"/v1/x-intel/{path}", headers=headers, params=params)


# X1 ---------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "missing", [x_intel.DB_ENV, x_intel.WORKSPACE_ENV, x_intel.DENYLIST_ENV]
)
def test_x1_missing_configuration_fails_closed(
    monkeypatch, env, harness, platform, owner_x, missing
):
    monkeypatch.setenv(missing, "")
    r = get(harness.client(platform), owner_x, "signals")
    assert r.status_code == 503
    assert r.json()["detail"]["error"] == "x_intel_not_configured"


def test_x1_database_down_is_503(monkeypatch, env, harness, platform, owner_x):
    monkeypatch.setenv(
        x_intel.DB_ENV,
        "host=/nonexistent port=1 user=nobody dbname=none connect_timeout=1",
    )
    r = get(harness.client(platform), owner_x, "status")
    assert (r.status_code, r.json()["detail"]["error"]) == (503, "unavailable")


# X2 ---------------------------------------------------------------------------------------------------


def test_x2_needs_the_read_scope(api, harness, platform):
    r = get(api, mint(harness, platform, OWNER_WS, {"intake.source:read"}), "signals")
    assert r.status_code == 403


def test_x2_other_workspace_is_not_found(api, harness, platform):
    r = get(
        api, mint(harness, platform, uuid.uuid4(), {"intake.x-post:read"}), "signals"
    )
    assert r.status_code == 404


def test_x2_no_token_is_401(api):
    assert api.get("/v1/x-intel/signals").status_code == 401


# X3 + X4 ----------------------------------------------------------------------------------------------


def test_x4_signals_rank_window_and_screen(api, owner_x):
    body = get(api, owner_x, "signals").json()
    assert [s["post_id"] for s in body["items"]] == [
        "1",
        "2",
        "6",
        "5",
    ]  # 3 withheld, 4 too old
    assert body["withheld"] == 1
    assert "acme" not in str(body).casefold()


def test_x4_signals_recent_order_and_filters(api, owner_x):
    recent = get(api, owner_x, "signals", order="recent").json()["items"]
    assert [s["post_id"] for s in recent] == ["5", "1", "2", "6"]
    urgent = get(api, owner_x, "signals", alert="urgent").json()["items"]
    assert [s["post_id"] for s in urgent] == ["1"]
    assert [
        s["post_id"] for s in get(api, owner_x, "signals", alert="any").json()["items"]
    ] == ["1", "2"]
    tech = get(api, owner_x, "signals", domain="D5 Technology").json()["items"]
    assert [s["post_id"] for s in tech] == ["1"]
    scored = get(api, owner_x, "signals", min_score=3).json()["items"]
    assert [s["post_id"] for s in scored] == ["2"]
    week = get(api, owner_x, "signals", since="2000-01-01T00:00:00Z", limit=10).json()[
        "items"
    ]
    assert "4" in [s["post_id"] for s in week]
    assert [
        s["post_id"] for s in get(api, owner_x, "signals", limit=1).json()["items"]
    ] == ["1"]


def test_x4_like_wildcards_are_text(api, owner_x):
    assert [
        s["post_id"] for s in get(api, owner_x, "signals", q="100%_").json()["items"]
    ] == ["6"]
    assert [
        s["post_id"] for s in get(api, owner_x, "signals", q="%").json()["items"]
    ] == ["6"]  # literal %
    assert get(api, owner_x, "signals", q="9%").json()["items"] == []


def test_x4_long_text_is_cut(api, owner_x):
    five = next(
        s for s in get(api, owner_x, "signals").json()["items"] if s["post_id"] == "5"
    )
    assert len(five["post_text"]) == x_intel.TEXT_CAP
    assert five["post_text"].endswith("…")


def test_x3_domains_window_and_mask(api, owner_x):
    body = get(api, owner_x, "domains").json()
    assert body["items"][0] == {
        "domain": "D2 Economy & Money",
        "signals": 8,
        "alerts": 2,
        "urgent": 0,
        "opportunities": 1,
        "strong_sources": 1,
    }
    assert [d["domain"] for d in body["items"]] == [
        "D2 Economy & Money",
        x_intel.WITHHELD,
    ]  # 20-day row is out
    assert body["withheld"] == 1
    assert len(get(api, owner_x, "domains", days=30).json()["items"]) == 3


def test_x4_claims_open_and_all(api, owner_x):
    body = get(api, owner_x, "claims").json()
    assert [c["claim_id"] for c in body["items"]] == ["c1"]
    assert body["withheld"] == 1
    every = get(api, owner_x, "claims", state="all").json()["items"]
    assert [c["claim_id"] for c in every] == ["c1", "c3"]


def test_x4_analyses_default_to_the_newest_week(api, owner_x):
    body = get(api, owner_x, "analyses").json()
    assert body["week"] == "2026-W45"
    assert [a["item"] for a in body["items"]] == ["TEST ai agents"]
    assert body["withheld"] == 1
    assert [
        a["item"]
        for a in get(api, owner_x, "analyses", week="2026-W44").json()["items"]
    ] == ["old"]


def test_x4_digests_and_status(api, owner_x):
    digests = get(api, owner_x, "digests").json()["items"]
    assert [d["digest_id"] for d in digests] == [
        "midday:2026-11-10",
        "morning:2026-11-10",
        "daily:2026-11-09",
    ]
    assert "tokens_in" not in digests[0]
    status = get(api, owner_x, "status").json()
    assert status["signals_24h"] == 5
    assert status["open_claims"] == 2
    assert status["latest_digest"]["digest_id"] == "midday:2026-11-10"
    assert status["latest_analysis_week"] == "2026-W45"


def test_watchlist_in_sheet_order_screened_and_filtered(api, owner_x):
    body = get(api, owner_x, "watchlist").json()
    assert [w["value"] for w in body["items"]] == [
        "TEST ai agents",
        "test_news",
        "#testdeals",  # no row number yet: last
    ]
    assert body["withheld"] == 1  # the Globex row
    assert body["items"][0] == {
        "requesting_chief": "Chief Data",
        "type": "keyword",
        "value": "TEST ai agents",
        "purpose": "TEST trend",
        "added_date": "2026-11-02",
        "last_used": None,
        "tag": "ai",
        "sheet_row": 2,
    }
    chief = get(api, owner_x, "watchlist", requesting_chief="Chief Sales").json()
    assert [w["value"] for w in chief["items"]] == ["#testdeals"]
    assert [
        w["value"]
        for w in get(api, owner_x, "watchlist", type="account").json()["items"]
    ] == ["test_news"]
    assert [
        w["value"] for w in get(api, owner_x, "watchlist", tag="ai").json()["items"]
    ] == ["TEST ai agents"]
    assert [
        w["value"] for w in get(api, owner_x, "watchlist", q="breaking").json()["items"]
    ] == ["test_news"]


def test_query_plan_by_id_screened_without_run_state(api, owner_x):
    body = get(api, owner_x, "query-plan").json()
    assert [r["query_id"] for r in body["items"]] == ["Q1", "Q2"]
    assert body["withheld"] == 1  # Q3 names Acme Corp
    assert "last_since_id" not in body["items"][0]
    assert body["items"][1]["avg_yield"] == 2.5
    assert [
        r["query_id"]
        for r in get(api, owner_x, "query-plan", status="active").json()["items"]
    ] == ["Q2"]
    assert [
        r["query_id"]
        for r in get(api, owner_x, "query-plan", q="lang:th").json()["items"]
    ] == ["Q2"]


def test_config_reads_need_the_scope_and_the_workspace(api, harness, platform):
    for path in ("watchlist", "query-plan"):
        assert (
            get(
                api, mint(harness, platform, OWNER_WS, {"intake.x-watch:read"}), path
            ).status_code
            == 403
        )
        assert (
            get(
                api, mint(harness, platform, uuid.uuid4(), {"intake.x-post:read"}), path
            ).status_code
            == 404
        )


# X5 ---------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("path", "params"),
    [
        ("signals", {"since": "yesterday"}),
        ("signals", {"order": "random"}),
        ("signals", {"alert": "loud"}),
        ("signals", {"limit": "0"}),
        ("signals", {"limit": "201"}),
        ("signals", {"min_score": "9"}),
        ("signals", {"q": "x" * 201}),
        ("domains", {"days": "31"}),
        ("claims", {"state": "maybe"}),
        ("digests", {"limit": "abc"}),
        ("watchlist", {"limit": "1001"}),
        ("watchlist", {"tag": "x" * 121}),
        ("query-plan", {"limit": "0"}),
        ("query-plan", {"status": "x" * 41}),
    ],
)
def test_x5_bad_input_is_422(api, owner_x, path, params):
    assert get(api, owner_x, path, **params).status_code == 422


# X6 ---------------------------------------------------------------------------------------------------


def test_x6_reader_role_is_read_only_and_narrow(lake):
    import psycopg

    with psycopg.connect(lake, autocommit=True) as conn:
        conn.execute("SET default_transaction_read_only = on")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("SELECT * FROM x_intel.secret_stuff")
    with psycopg.connect(lake, autocommit=True) as conn:
        conn.execute("SET default_transaction_read_only = on")
        with pytest.raises(psycopg.errors.ReadOnlySqlTransaction):
            conn.execute("DELETE FROM x_intel.claims")


def test_denylist_matcher():
    deny = x_intel.parse_denylist(DENY)
    assert deny == ("acme corp", "globex")
    assert x_intel.contains_term("ACME-CORP", deny)
    assert x_intel.contains_term("Ａｃｍｅ Corp", deny)  # NFKC full-width  # noqa: RUF001 - deliberate full-width letters
    assert x_intel.contains_term("a.c.m.e corp", deny)
    assert not x_intel.contains_term("acme", deny)


# MCP --------------------------------------------------------------------------------------------------


def test_mcp_x_intel_tools_read_through_the_api(api, harness, owner_x):
    import asyncio

    from cellkit.mcp import ToolFailed, build_server

    server = build_server(
        harness.cell,
        api,
        lambda: owner_x["Authorization"].removeprefix("Bearer "),
        read_only=True,
    )
    names = {t.name for t in asyncio.run(server.list_tools())}
    expected = {
        f"intake.x-intel.{n}"
        for n in (
            "signals",
            "domains",
            "claims",
            "analyses",
            "digests",
            "status",
            "watchlist",
            "query-plan",
        )
    }
    assert expected <= names
    urgent = str(
        asyncio.run(server.call_tool("intake.x-intel.signals", {"alert": "urgent"}))
    )
    assert "https://x.com/test/status/1" in urgent
    assert "status/2" not in urgent
    assert "midday:2026-11-10" in str(
        asyncio.run(server.call_tool("intake.x-intel.status", {}))
    )
    plan = str(asyncio.run(server.call_tool("intake.x-intel.query-plan", {})))
    assert "Q2" in plan
    assert "acme" not in plan.casefold()
    with pytest.raises(ToolFailed):
        asyncio.run(server.call_tool("intake.x-intel.signals", {"alert": "loud"}))
    with pytest.raises(ToolFailed):
        asyncio.run(server.call_tool("intake.x-intel.status", {"workspace": "x"}))


def test_x3_digests_are_screened(lake, api, owner_x):
    import psycopg

    with psycopg.connect(lake.replace(READER, "postgres"), autocommit=True) as conn:
        conn.execute(
            "UPDATE x_intel.digest_log SET error = 'answer names Globex' WHERE digest_id = 'daily:2026-11-09'"
        )
    body = get(api, owner_x, "digests").json()
    assert [d["digest_id"] for d in body["items"]] == [
        "midday:2026-11-10",
        "morning:2026-11-10",
    ]
    assert body["withheld"] == 1
    assert "globex" not in str(body).casefold()
    assert len(get(api, owner_x, "digests", limit=1).json()["items"]) == 1


def test_freshness_has_no_window(api, owner_x):
    rows = {
        r["dataset"]: r["newest"]
        for r in get(api, owner_x, "freshness").json()["items"]
    }
    assert set(rows) == {"x_signals", "claims", "x_analyses", "digest_log"}
    assert all(rows.values())
    assert get(api, owner_x, "freshness").json()["withheld"] == 0


def test_denylist_folds_compatibility_letters_before_case():
    deny = x_intel.parse_denylist("Acme Corp")
    bold = "\U0001d400\U0001d41c\U0001d426\U0001d41e-Corp"  # MATHEMATICAL BOLD "Acme" + "-Corp"
    assert x_intel.contains_term(bold, deny)
    full_width = "".join(
        chr(0xFF21 + i) for i in (0, 2, 12, 4)
    )  # "ACME" in full-width capitals
    assert x_intel.contains_term(full_width + "_corp", deny)


def test_x3_withheld_rows_never_make_a_page_short(lake, api, owner_x):
    import psycopg

    with psycopg.connect(lake.replace(READER, "postgres"), autocommit=True) as conn:
        conn.execute("DELETE FROM x_intel.mart_x_signal_priority")
        # 60 high-priority rows that name a client, then one clean row: more than one scan batch (50).
        for n in range(60):
            conn.execute(
                "INSERT INTO x_intel.mart_x_signal_priority (post_id, collected_at, post_text, priority)"
                " VALUES (%s, now(), 'TEST about Acme Corp', 9000 - %s)",
                (f"bad{n:02d}", n),
            )
        conn.execute(
            "INSERT INTO x_intel.mart_x_signal_priority (post_id, collected_at, post_text, priority)"
            " VALUES ('clean', now(), 'TEST clean', 1)"
        )
    body = get(api, owner_x, "signals", limit=1).json()
    assert [s["post_id"] for s in body["items"]] == ["clean"]
    assert body["withheld"] == 60
    assert body["scan_capped"] is False


def test_scan_stops_at_the_cap(monkeypatch, lake, api, owner_x):
    import psycopg

    monkeypatch.setattr(x_intel, "SCAN_CAP", 50)
    with psycopg.connect(lake.replace(READER, "postgres"), autocommit=True) as conn:
        conn.execute("DELETE FROM x_intel.mart_x_signal_priority")
        for n in range(80):
            conn.execute(
                "INSERT INTO x_intel.mart_x_signal_priority (post_id, collected_at, post_text, priority)"
                " VALUES (%s, now(), 'TEST Acme Corp', 100 - %s)",
                (f"bad{n:02d}", n),
            )
    body = get(api, owner_x, "signals", limit=1).json()
    assert body["items"] == []
    assert body["scan_capped"] is True


def test_domains_count_the_hour_that_straddles_the_cutoff(lake, api, owner_x):
    import psycopg

    with psycopg.connect(lake.replace(READER, "postgres"), autocommit=True) as conn:
        conn.execute("DELETE FROM x_intel.mart_x_domain_hourly")
        # The bucket that holds "now - 1 day": its signals may be inside the window, so it must count.
        conn.execute(
            "INSERT INTO x_intel.mart_x_domain_hourly VALUES (date_trunc('hour', (now() - interval '1 day')"
            " AT TIME ZONE 'Asia/Bangkok'), 'D5 Technology', 4, 0, 0, 0, 0, 1),"
            " (date_trunc('hour', (now() - interval '1 day') AT TIME ZONE 'Asia/Bangkok') - interval '1 hour',"
            " 'D5 Technology', 100, 0, 0, 0, 0, 1)"
        )
    body = get(api, owner_x, "domains", days=1).json()
    assert [(d["domain"], d["signals"]) for d in body["items"]] == [
        ("D5 Technology", 4)
    ]
    assert body["since"].endswith(":00:00+00:00") or body["since"].endswith(":00:00Z")


def test_each_request_reads_one_snapshot(monkeypatch, api, owner_x):
    seen = []
    real = x_intel._scan

    def spy(conn, *args, **kwargs):
        seen.append(
            conn.execute("SHOW transaction_isolation").fetchone()[
                "transaction_isolation"
            ]
        )
        seen.append(
            conn.execute("SHOW transaction_read_only").fetchone()[
                "transaction_read_only"
            ]
        )
        return real(conn, *args, **kwargs)

    monkeypatch.setattr(x_intel, "_scan", spy)
    assert get(api, owner_x, "signals").status_code == 200
    assert seen == ["repeatable read", "on"]
