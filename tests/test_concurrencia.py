"""50 envíos del MISMO pedido al mismo tiempo, desde dos "cajeros" distintos.

Con la regla, sólo uno puede ser "nuevo". Se prueba con la libreta en memoria
y, si existe TEST_REDIS_URL (make test la pone), también con Redis.
"""

import asyncio
import os
import uuid

import pytest

from cafenube.libreta import LibretaMemoria, LibretaRedis

TIPOS = ["memoria"] + (["redis"] if os.getenv("TEST_REDIS_URL") else [])
DATOS = {"pedido_id": "x", "sucursal": "centro",
         "bebidas": [{"bebida": "latte", "cantidad": 1}], "total": 55}


async def nueva_libreta(tipo):
    if tipo == "memoria":
        return LibretaMemoria()
    libreta = LibretaRedis(os.environ["TEST_REDIS_URL"])
    await libreta.borrar_todo()
    return libreta


async def cincuenta_a_la_vez(tipo, idempotente):
    libreta = await nueva_libreta(tipo)
    pid = str(uuid.uuid4())
    resultados = await asyncio.gather(*(
        libreta.anotar(pid, "huella", DATOS, f"api-{i % 2 + 1}", idempotente) for i in range(50)))
    resumen = await libreta.resumen()
    await libreta.cerrar()
    return [r for r, _ in resultados], resumen


@pytest.mark.parametrize("tipo", TIPOS)
def test_con_regla_solo_uno_es_nuevo(tipo):
    resultados, resumen = asyncio.run(cincuenta_a_la_vez(tipo, idempotente=True))
    assert resultados.count("nuevo") == 1
    assert resultados.count("repetido") == 49
    assert resumen["en_fila"] == 1            # el barista lo prepara una sola vez


@pytest.mark.parametrize("tipo", TIPOS)
def test_sin_regla_entran_los_cincuenta(tipo):
    resultados, resumen = asyncio.run(cincuenta_a_la_vez(tipo, idempotente=False))
    assert resultados.count("nuevo") == 50
    assert resumen["en_fila"] == 50           # se prepararía 50 veces
