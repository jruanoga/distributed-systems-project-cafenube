"""La "libreta": donde se anotan los pedidos y la fila de pendientes.

Hay dos versiones con los mismos métodos:

* LibretaRedis   -> la comparten las dos APIs y los baristas (sistema DISTRIBUIDO).
* LibretaMemoria -> un diccionario dentro de un solo proceso (sistema CENTRALIZADO).

LA REGLA (idempotencia)
-----------------------
Cada pedido trae un pedido_id que inventa el cliente ANTES de enviarlo, y lo
repite si tiene que reintentar.

    ¿ya existe ese pedido_id?
        sí, con el mismo contenido  -> "repetido"  (no se anota ni se prepara otra vez)
        sí, con otro contenido      -> "conflicto" (error del cliente)
        no                          -> "nuevo"     (se anota y se forma en la fila)

Revisar y anotar tiene que pasar en UN SOLO PASO. Si fueran dos pasos
("revisar" y luego "anotar"), las dos APIs podrían revisar al mismo tiempo,
ver las dos "no existe" y anotar el pedido dos veces. En Redis eso se logra
con un script Lua: Redis ejecuta los scripts de uno en uno, sin mezclarlos.

Con idempotente=False se usa la versión SIN REGLA: anota y forma el pedido
en la fila siempre. Existe sólo para demostrar qué pasa sin la regla.
"""

from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone

PEDIDO = "cafenube:pedido:"     # un hash por pedido
FILA = "cafenube:fila"          # lista con los pedido_id pendientes de preparar


class LibretaNoDisponible(Exception):
    """No se pudo hablar con Redis: no sabemos si el pedido quedó anotado."""


def ahora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def vista(reg: dict) -> dict:
    """Lo que ve el cliente cuando consulta un pedido."""
    return {
        **json.loads(reg["datos"]),
        "estado": reg["estado"],
        "recibido_por": reg.get("recibido_por"),
        "recibido_en": reg.get("recibido_en"),
        "preparado_por": reg.get("preparado_por") or None,
        "listo_en": reg.get("listo_en") or None,
        "veces_preparado": int(reg.get("veces_preparado", 0)),
        "repeticiones": int(reg.get("repeticiones", 0)),
    }


# ---------------------------------------------------------------------------
# Versión centralizada: todo en la memoria de UN proceso
# ---------------------------------------------------------------------------
class LibretaMemoria:
    tipo = "memoria"

    def __init__(self) -> None:
        self.pedidos: dict[str, dict] = {}
        self.fila: asyncio.Queue[str] = asyncio.Queue()

    async def anotar(self, pid, huella, datos, api, idempotente=True):
        # No hay ningún "await" entre revisar y anotar, así que nadie más
        # puede meterse en medio: es un solo paso dentro de este proceso.
        reg = self.pedidos.get(pid)
        if idempotente and reg:
            if reg["huella"] == huella:
                reg["repeticiones"] += 1
                return "repetido", vista(reg)
            return "conflicto", None
        anterior = reg or {}
        reg = {"huella": huella, "datos": json.dumps(datos), "estado": "RECIBIDO",
               "recibido_en": ahora(), "recibido_por": api,
               "veces_preparado": anterior.get("veces_preparado", 0),
               "repeticiones": anterior.get("repeticiones", 0)}
        self.pedidos[pid] = reg
        self.fila.put_nowait(pid)
        return "nuevo", vista(reg)

    async def consultar(self, pid):
        reg = self.pedidos.get(pid)
        return vista(reg) if reg else None

    async def siguiente(self, segundos_espera):
        try:
            return await asyncio.wait_for(self.fila.get(), segundos_espera)
        except asyncio.TimeoutError:
            return None

    async def empezar(self, pid, barista):
        if pid in self.pedidos:
            self.pedidos[pid].update(estado="PREPARANDO", preparado_por=barista)

    async def terminar(self, pid):
        reg = self.pedidos.get(pid)
        if reg:
            reg.update(estado="LISTO", listo_en=ahora())
            reg["veces_preparado"] += 1

    async def resumen(self):
        return _resumen([self.pedidos[p] for p in self.pedidos], self.fila.qsize(), self.tipo)

    async def borrar_todo(self):
        self.__init__()

    async def ping(self):
        return True

    async def cerrar(self):
        pass


# ---------------------------------------------------------------------------
# Versión distribuida: la libreta vive en Redis y la comparten todos
# ---------------------------------------------------------------------------
ANOTAR_CON_REGLA = """
-- KEYS[1] = cafenube:pedido:<id>      KEYS[2] = cafenube:fila
-- ARGV: 1=huella 2=datos 3=hora 4=api 5=pedido_id
local huella = redis.call('HGET', KEYS[1], 'huella')
if huella then
  if huella == ARGV[1] then
    redis.call('HINCRBY', KEYS[1], 'repeticiones', 1)
    return 'repetido'
  end
  return 'conflicto'
end
redis.call('HSET', KEYS[1], 'huella', ARGV[1], 'datos', ARGV[2], 'estado', 'RECIBIDO',
           'recibido_en', ARGV[3], 'recibido_por', ARGV[4],
           'veces_preparado', 0, 'repeticiones', 0)
redis.call('RPUSH', KEYS[2], ARGV[5])
return 'nuevo'
"""


class LibretaRedis:
    tipo = "redis"

    def __init__(self, url: str) -> None:
        import redis.asyncio as aioredis
        self.r = aioredis.from_url(url, decode_responses=True, socket_connect_timeout=2)
        self._anotar = self.r.register_script(ANOTAR_CON_REGLA)

    async def _llamar(self, coro):
        import redis.exceptions as e
        try:
            return await coro
        except (e.ConnectionError, e.TimeoutError, OSError) as err:
            raise LibretaNoDisponible(str(err)) from err

    async def anotar(self, pid, huella, datos, api, idempotente=True):
        llave = PEDIDO + pid
        if idempotente:
            resultado = await self._llamar(self._anotar(
                keys=[llave, FILA], args=[huella, json.dumps(datos), ahora(), api, pid]))
        else:
            # SIN REGLA: anota y forma en la fila sin revisar nada.
            p = self.r.pipeline()
            p.hset(llave, mapping={"huella": huella, "datos": json.dumps(datos),
                                   "estado": "RECIBIDO", "recibido_en": ahora(),
                                   "recibido_por": api})
            p.rpush(FILA, pid)
            await self._llamar(p.execute())
            resultado = "nuevo"
        if resultado == "conflicto":
            return resultado, None
        return resultado, await self.consultar(pid)

    async def consultar(self, pid):
        reg = await self._llamar(self.r.hgetall(PEDIDO + pid))
        return vista(reg) if reg else None

    async def siguiente(self, segundos_espera):
        r = await self._llamar(self.r.blpop([FILA], timeout=segundos_espera))
        return r[1] if r else None

    async def empezar(self, pid, barista):
        await self._llamar(self.r.hset(PEDIDO + pid, mapping={
            "estado": "PREPARANDO", "preparado_por": barista}))

    async def terminar(self, pid):
        p = self.r.pipeline()
        p.hset(PEDIDO + pid, mapping={"estado": "LISTO", "listo_en": ahora()})
        p.hincrby(PEDIDO + pid, "veces_preparado", 1)
        await self._llamar(p.execute())

    async def resumen(self):
        async def leer():
            regs = []
            async for k in self.r.scan_iter(match=PEDIDO + "*", count=500):
                regs.append(await self.r.hmget(k, "estado", "veces_preparado"))
            return regs, await self.r.llen(FILA)
        regs, en_fila = await self._llamar(leer())
        regs = [{"estado": e, "veces_preparado": int(v or 0)} for e, v in regs]
        return _resumen(regs, en_fila, self.tipo)

    async def borrar_todo(self):
        async def borrar():
            llaves = [k async for k in self.r.scan_iter(match="cafenube:*", count=1000)]
            for i in range(0, len(llaves), 500):
                await self.r.delete(*llaves[i:i + 500])
        await self._llamar(borrar())

    async def ping(self):
        return await self._llamar(self.r.ping())

    async def cerrar(self):
        await self.r.aclose()


def _resumen(regs: list[dict], en_fila: int, tipo: str) -> dict:
    por_estado: dict[str, int] = {}
    for r in regs:
        por_estado[r["estado"]] = por_estado.get(r["estado"], 0) + 1
    return {
        "libreta": tipo,
        "pedidos": len(regs),
        "en_fila": en_fila,
        "por_estado": por_estado,
        "preparaciones": sum(r["veces_preparado"] for r in regs),
        "pedidos_preparados_mas_de_una_vez": sum(r["veces_preparado"] > 1 for r in regs),
    }


def crear_libreta(tipo: str, redis_url: str):
    return LibretaMemoria() if tipo == "memoria" else LibretaRedis(redis_url)
