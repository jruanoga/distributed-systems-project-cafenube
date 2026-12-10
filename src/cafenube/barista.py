"""Barista (worker): toma el siguiente pedido de la fila y lo prepara.

Distribuido:   python -m cafenube.barista     (un proceso por barista)
Centralizado:  la API arranca baristas como tareas dentro de su mismo proceso.
"""

import asyncio
import os
import signal
import socket

from .libreta import LibretaNoDisponible, crear_libreta
from .menu import tiempo_preparacion
from .registro import log


async def trabajar(libreta, nombre: str, escala: float, alto: asyncio.Event) -> None:
    quien = f"barista:{nombre}"
    log(quien, "listo_para_trabajar", libreta=libreta.tipo)
    while not alto.is_set():
        try:
            pid = await libreta.siguiente(segundos_espera=1)
            if pid is None:
                continue                       # fila vacía, volver a esperar
            pedido = await libreta.consultar(pid)
            if pedido is None:
                continue                       # se borró la libreta entre corridas
            await libreta.empezar(pid, nombre)
            segundos = tiempo_preparacion(pedido["bebidas"], escala)
            log(quien, "preparando", pedido_id=pid, segundos=round(segundos, 2))
            await asyncio.sleep(segundos)      # "preparar" = esperar ese tiempo
            await libreta.terminar(pid)
            log(quien, "pedido_listo", pedido_id=pid)
        except LibretaNoDisponible as e:
            log(quien, "sin_libreta", error=str(e))
            await asyncio.sleep(1)


async def main() -> None:
    nombre = os.getenv("BARISTA") or socket.gethostname()
    libreta = crear_libreta(os.getenv("LIBRETA", "redis"),
                            os.getenv("REDIS_URL", "redis://localhost:6379/0"))
    alto = asyncio.Event()
    for s in (signal.SIGTERM, signal.SIGINT):
        asyncio.get_running_loop().add_signal_handler(s, alto.set)
    await trabajar(libreta, nombre, float(os.getenv("ESCALA", "0.01")), alto)
    await libreta.cerrar()


if __name__ == "__main__":
    asyncio.run(main())
