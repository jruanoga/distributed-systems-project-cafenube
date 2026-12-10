"""Pruebas del contrato de POST /pedidos y GET /pedidos/{id}.

Usan la API real con la libreta en memoria: no necesitan Docker ni Redis.
"""

import time
import uuid

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def api(monkeypatch):
    monkeypatch.setenv("LIBRETA", "memoria")
    monkeypatch.setenv("BARISTAS_INTERNOS", "1")
    monkeypatch.setenv("ESCALA", "0.001")
    from cafenube.api import app
    with TestClient(app) as cliente:
        yield cliente


def pedido(**cambios):
    p = {"pedido_id": str(uuid.uuid4()), "sucursal": "centro",
         "bebidas": [{"bebida": "latte", "cantidad": 2}, {"bebida": "espresso", "cantidad": 1}]}
    return {**p, **cambios}


def esperar_listo(api, pid):
    for _ in range(200):
        p = api.get(f"/pedidos/{pid}").json()
        if p["estado"] == "LISTO" and api.get("/resumen").json()["en_fila"] == 0:
            return p
        time.sleep(0.02)
    raise AssertionError("no llegó a LISTO")


def test_pedido_nuevo_202(api):
    r = api.post("/pedidos", json=pedido())
    assert r.status_code == 202
    assert r.json()["resultado"] == "nuevo" and r.json()["estado"] == "RECIBIDO"
    assert r.json()["total"] == 2 * 55 + 35


def test_reenvio_igual_200_y_no_se_duplica(api):
    p = pedido()
    api.post("/pedidos", json=p)
    r = api.post("/pedidos", json=p)
    assert r.status_code == 200 and r.json()["resultado"] == "repetido"
    assert esperar_listo(api, p["pedido_id"])["veces_preparado"] == 1


def test_orden_de_bebidas_no_importa(api):
    p = pedido()
    api.post("/pedidos", json=p)
    assert api.post("/pedidos", json={**p, "bebidas": p["bebidas"][::-1]}).status_code == 200


def test_mismo_contenido_otro_id_son_dos_pedidos(api):
    p = pedido()
    assert api.post("/pedidos", json=p).status_code == 202
    assert api.post("/pedidos", json={**p, "pedido_id": str(uuid.uuid4())}).status_code == 202
    assert api.get("/resumen").json()["pedidos"] == 2


def test_mismo_id_otro_contenido_409(api):
    p = pedido()
    api.post("/pedidos", json=p)
    r = api.post("/pedidos", json={**p, "bebidas": [{"bebida": "chai", "cantidad": 1}]})
    assert r.status_code == 409


@pytest.mark.parametrize("cambio", [
    {"pedido_id": "no-es-uuid"},
    {"sucursal": "luna"},
    {"bebidas": [{"bebida": "mocha", "cantidad": 1}]},
    {"bebidas": [{"bebida": "latte", "cantidad": 0}]},
    {"bebidas": []},
])
def test_datos_invalidos_422(api, cambio):
    assert api.post("/pedidos", json=pedido(**cambio)).status_code == 422
    assert api.get("/resumen").json()["pedidos"] == 0


def test_consultar_inexistente_404(api):
    assert api.get(f"/pedidos/{uuid.uuid4()}").status_code == 404


def test_sin_la_regla_se_prepara_dos_veces(api):
    """La prueba de que la regla sirve: si la apagamos, el reenvío se prepara otra vez."""
    api.post("/admin/config", json={"idempotencia": False})
    p = pedido()
    api.post("/pedidos", json=p)
    esperar_listo(api, p["pedido_id"])
    api.post("/pedidos", json=p)              # el cliente reintenta
    assert esperar_listo(api, p["pedido_id"])["veces_preparado"] == 2
