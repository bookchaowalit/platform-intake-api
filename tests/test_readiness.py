"""GET /readyz: 200 when the API role reaches its tables, 503 without a reason when not."""

from dataclasses import replace


def test_readyz_is_200_when_the_api_role_reaches_its_tables(client):
    response = client.get("/readyz")
    assert (response.status_code, response.json()) == (200, {"status": "ready"})
    assert response.headers["cache-control"] == "no-store"


def test_readyz_is_503_when_the_database_is_gone(harness, platform):
    gone = replace(harness.cluster, socket_dir=harness.cluster.socket_dir / "missing")
    with replace(harness, cluster=gone).client(platform) as client:
        response = client.get("/readyz")
        assert (response.status_code, response.json()) == (503, {"status": "not_ready"})
        assert client.get("/health").status_code == 200
