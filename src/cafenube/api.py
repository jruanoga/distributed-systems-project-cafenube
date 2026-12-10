"""API de CaféNube (el "cajero").

POST /pedidos            anotar un pedido
GET  /pedidos/{id}       consultar su estado: RECIBIDO -> PREPARANDO -> LISTO
GET  /menu  /salud  /resumen
POST /admin/config       interruptores para las demos (regla y demora)
POST /admin/borrar       vaciar la libreta

Respuestas de POST /pedidos:
  202  nuevo       se anotó y se formó en la fila
  200  repetido    ya estaba anotado; NO se anota otra vez
  409  conflicto   ese pedido_id ya existe con otro contenido
  422  inválido    sucursal, bebida o cantidad incorrecta
  503  sin libreta Redis no respondió: no sabemos si quedó anotado
"""

import asyncio
import hashlib
import json
import os
import socket
from contextlib import asynccontextmanager
from uuid import UUID

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from .barista import trabajar
from .libreta import LibretaNoDisponible, crear_libreta
from .menu import MENU, SUCURSALES, total
from .registro import log

YO = os.getenv("NOMBRE") or socket.gethostname()      # api-1, api-2 o central


class Bebida(BaseModel):
    bebida: str
    cantidad: int = Field(ge=1, le=10)


class Pedido(BaseModel):
    pedido_id: UUID = Field(description="Lo inventa el cliente ANTES de enviar y lo repite al reintentar")
    sucursal: str
    bebidas: list[Bebida] = Field(min_length=1, max_length=10)


class Config(BaseModel):
    idempotencia: bool = True   # False = SIN LA REGLA (para ver cómo truena)
    demora_ms: int = Field(0, ge=0, le=30000)   # tardar en contestar DESPUÉS de anotar


def huella(p: Pedido) -> str:
    """Resumen del contenido. El orden de las bebidas no importa."""
    contenido = {"sucursal": p.sucursal,
                 "bebidas": sorted([b.bebida, b.cantidad] for b in p.bebidas)}
    return hashlib.sha256(json.dumps(contenido).encode()).hexdigest()


def respuesta(codigo: int, cuerpo: dict) -> JSONResponse:
    return JSONResponse(status_code=codigo, content=cuerpo, headers={"X-Atendido-Por": YO})


@asynccontextmanager
async def arranque(app: FastAPI):
    app.state.libreta = crear_libreta(os.getenv("LIBRETA", "redis"),
                                      os.getenv("REDIS_URL", "redis://localhost:6379/0"))
    app.state.config = Config()
    app.state.alto = asyncio.Event()
    # Sólo en modo centralizado: los baristas viven dentro de este mismo proceso.
    n = int(os.getenv("BARISTAS_INTERNOS", "0"))
    tareas = [asyncio.create_task(trabajar(app.state.libreta, f"{YO}-b{i + 1}",
                                           float(os.getenv("ESCALA", "0.01")), app.state.alto))
              for i in range(n)]
    log(f"api:{YO}", "api_lista", libreta=app.state.libreta.tipo, baristas_internos=n)
    yield
    app.state.alto.set()
    await asyncio.gather(*tareas, return_exceptions=True)
    await app.state.libreta.cerrar()


app = FastAPI(title="CaféNube", lifespan=arranque)


@app.middleware("http")
async def marcar_quien_atiende(request, call_next):
    r = await call_next(request)
    r.headers["X-Atendido-Por"] = YO
    return r


@app.post("/pedidos")
async def recibir_pedido(p: Pedido):
    pid = str(p.pedido_id)
    if p.sucursal not in SUCURSALES:
        return respuesta(422, {"error": "sucursal_desconocida", "detalle": p.sucursal})
    fuera = [b.bebida for b in p.bebidas if b.bebida not in MENU]
    if fuera:
        return respuesta(422, {"error": "bebida_desconocida", "detalle": fuera})

    bebidas = [b.model_dump() for b in p.bebidas]
    datos = {"pedido_id": pid, "sucursal": p.sucursal, "bebidas": bebidas, "total": total(bebidas)}
    cfg: Config = app.state.config

    try:
        resultado, pedido = await app.state.libreta.anotar(
            pid, huella(p), datos, YO, idempotente=cfg.idempotencia)
    except LibretaNoDisponible:
        log(f"api:{YO}", "sin_libreta", pedido_id=pid)
        return respuesta(503, {"error": "sin_libreta", "pedido_id": pid,
                               "detalle": "No sé si quedó anotado. Reintenta con el MISMO pedido_id."})

    log(f"api:{YO}", f"pedido_{resultado}", pedido_id=pid)

    if cfg.demora_ms:              # simula un cajero lento: ya anotó, pero tarda en avisar
        await asyncio.sleep(cfg.demora_ms / 1000)

    if resultado == "nuevo":
        return respuesta(202, {**pedido, "resultado": "nuevo"})
    if resultado == "repetido":
        return respuesta(200, {**pedido, "resultado": "repetido"})
    return respuesta(409, {"error": "conflicto", "pedido_id": pid,
                           "detalle": "Ese pedido_id ya existe con otro contenido."})


@app.get("/pedidos/{pid}")
async def consultar_pedido(pid: UUID):
    try:
        pedido = await app.state.libreta.consultar(str(pid))
    except LibretaNoDisponible:
        return respuesta(503, {"error": "sin_libreta"})
    if pedido is None:
        return respuesta(404, {"error": "no_existe"})
    return pedido


@app.get("/menu")
async def menu():
    return {"sucursales": SUCURSALES, "bebidas": MENU}


@app.get("/salud")
async def salud():
    try:
        await app.state.libreta.ping()
        return {"ok": True, "api": YO, "libreta": app.state.libreta.tipo}
    except LibretaNoDisponible:
        return respuesta(503, {"ok": False, "api": YO})


@app.get("/resumen")
async def resumen():
    try:
        return {"api": YO, **await app.state.libreta.resumen(),
                "config": app.state.config.model_dump()}
    except LibretaNoDisponible:
        return respuesta(503, {"error": "sin_libreta"})


@app.post("/admin/config")
async def cambiar_config(cfg: Config):
    app.state.config = cfg
    log(f"api:{YO}", "config", **cfg.model_dump())
    return cfg.model_dump()


@app.post("/admin/borrar")
async def borrar():
    await app.state.libreta.borrar_todo()
    log(f"api:{YO}", "libreta_borrada")
    return {"borrado": True}
