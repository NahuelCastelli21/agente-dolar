import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

from agente_dolar import api  # noqa: E402


@pytest.fixture
def client(agent, monkeypatch):
    monkeypatch.setattr(api, "agent", lambda: agent)
    return TestClient(api.app)


def test_salud(client):
    assert client.get("/salud").json()["estado"] == "ok"


def test_preguntar(client):
    data = client.post("/preguntar", json={"pregunta": "¿Cuál es la brecha?"}).json()
    assert data["estado"] == "ok" and data["graficos"]


def test_fuente(client):
    assert client.get("/fuente").json()["fuente"] == "ejemplo sintético"


def test_resumen(client):
    tarjetas = client.get("/resumen").json()
    assert [t["nombre"] for t in tarjetas] == ["Oficial", "Blue", "MEP", "CCL"]
    assert all(t["venta"] > 0 for t in tarjetas)
