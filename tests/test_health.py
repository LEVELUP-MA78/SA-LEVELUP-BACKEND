import pytest


@pytest.mark.essenciais
def test_health_200(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
