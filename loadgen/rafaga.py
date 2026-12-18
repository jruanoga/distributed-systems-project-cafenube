"""Ráfaga de pedidos: muchos clientes pidiendo al mismo tiempo.

Qué hace:
  1. Arma N pedidos con --semilla (misma semilla = mismos pedidos).
     El pedido_id sale de --corrida: si repites la corrida, mandas los MISMOS pedidos.
  2. Agrega reenvíos a propósito (--repetidos 0.1 = 10 %): el mismo pedido otra vez,
     como un cliente que le dio doble clic.
  3. Los manda todos a la vez (--concurrencia). Si una petición tarda más de
     --timeout o falla, el cliente REINTENTA con el mismo pedido_id en la siguiente URL.
  4. Espera a que los baristas terminen y revisa cada pedido:
     ¿cuántas veces se preparó? Debe ser 1.

Guarda: experiments/corridas/<corrida>.csv (una fila por petición HTTP)
        y una fila de resumen en experiments/bitacora.csv
"""

import argparse
import asyncio
import csv
import os
import random
import statistics
import time
import uuid
from datetime import datetime

import httpx

BEBIDAS = ["espresso", "americano", "latte", "capuchino", "chai", "frappe"]
SUCURSALES = ["centro", "norte", "sur"]
TERMINA = {202: "nuevo", 200: "repetido", 409: "conflicto", 422: "invalido"}


def armar_pedidos(semilla, corrida, n, repetidos):
    azar = random.Random(semilla)
    espacio = uuid.uuid5(uuid.NAMESPACE_URL, f"cafenube/{corrida}")
    pedidos = []
    for i in range(n):
        pedidos.append({
            "pedido_id": str(uuid.uuid5(espacio, str(i))),
            "sucursal": azar.choice(SUCURSALES),
            "bebidas": [{"bebida": azar.choice(BEBIDAS), "cantidad": azar.randint(1, 3)}
                        for _ in range(azar.randint(1, 3))],
        })
    envios = [(p, "original") for p in pedidos]
    envios += [(p, "reenvio") for p in azar.sample(pedidos, round(repetidos * n))]
    azar.shuffle(envios)
    return pedidos, envios


async def enviar(clientes, urls, k, pedido, tipo, args, filas, t0):
    """Un cliente: manda su pedido y reintenta si no obtiene respuesta clara."""
    inicio = time.perf_counter()
    for intento in range(1, args.reintentos + 2):
        url = urls[(k + intento - 1) % len(urls)]        # cada reintento va a otra URL
        t = time.perf_counter()
        try:
            r = await clientes[url].post(f"{url}/pedidos", json=pedido, timeout=args.timeout)
            resultado = TERMINA.get(r.status_code, f"http_{r.status_code}")
            quien = r.headers.get("X-Atendido-Por")
        except httpx.TimeoutException:
            resultado, quien = "timeout", None
        except httpx.TransportError:
            resultado, quien = "sin_conexion", None
        filas.append({"pedido_id": pedido["pedido_id"], "tipo": tipo, "intento": intento,
                      "url": url, "atendido_por": quien, "resultado": resultado,
                      "ms": round((time.perf_counter() - t) * 1000, 1),
                      "segundo": round(t - t0, 3)})
        if resultado in TERMINA.values():
            return resultado, (time.perf_counter() - inicio) * 1000
        await asyncio.sleep(0.2 * intento)                # esperar un poco antes de reintentar
    return resultado, None


async def esperar_listos(cliente, url, pedidos, segundos):
    """Espera a que la fila esté vacía y todo esté LISTO; luego consulta cada pedido."""
    limite = time.monotonic() + segundos
    while time.monotonic() < limite:
        r = (await cliente.get(f"{url}/resumen", timeout=10)).json()
        if r["en_fila"] == 0 and set(r["por_estado"]) <= {"LISTO"}:
            break
        await asyncio.sleep(0.5)
    estados = {}
    for p in pedidos:
        r = await cliente.get(f"{url}/pedidos/{p['pedido_id']}", timeout=5)
        estados[p["pedido_id"]] = r.json() if r.status_code == 200 else {"estado": "NO_EXISTE"}
    return estados


def percentil(valores, p):
    if not valores:
        return None
    v = sorted(valores)
    return round(v[min(len(v) - 1, int(p / 100 * len(v)))], 1)


async def main(args):
    urls = [u.rstrip("/") for u in args.url.split(",")]
    limites = httpx.Limits(max_connections=args.concurrencia)
    # Un cliente HTTP por URL (si comparten uno solo, el generador se vuelve el cuello de botella).
    clientes = {u: httpx.AsyncClient(limits=limites) for u in urls}
    try:
        if args.borrar:
            await clientes[urls[0]].post(f"{urls[0]}/admin/borrar")
        pedidos, envios = armar_pedidos(args.semilla, args.corrida, args.pedidos, args.repetidos)
        print(f"[{args.corrida}] {len(pedidos)} pedidos + {len(envios) - len(pedidos)} reenvíos "
              f"a propósito, {args.concurrencia} a la vez, contra {', '.join(urls)}")

        filas = []
        lugar = asyncio.Semaphore(args.concurrencia)

        async def uno(k, pedido, tipo):
            async with lugar:
                return await enviar(clientes, urls, k, pedido, tipo, args, filas, t0)

        t0 = time.perf_counter()
        res = await asyncio.gather(*(uno(k, p, t) for k, (p, t) in enumerate(envios)))
        duracion = time.perf_counter() - t0
        estados = await esperar_listos(clientes[urls[0]], urls[0], pedidos, args.esperar)
    finally:
        for c in clientes.values():
            await c.aclose()

    # ------------------------------ resultados ------------------------------
    cuenta = {}
    for f in filas:
        cuenta[f["resultado"]] = cuenta.get(f["resultado"], 0) + 1
    reparto = {}
    for f in filas:
        if f["atendido_por"]:
            reparto[f["atendido_por"]] = reparto.get(f["atendido_por"], 0) + 1
    latencias = [ms for _, ms in res if ms is not None]
    sin_respuesta = sum(1 for r, _ in res if r not in TERMINA.values())
    listos = sum(e["estado"] == "LISTO" for e in estados.values())
    dobles = sum(e.get("veces_preparado", 0) > 1 for e in estados.values())
    preparaciones = sum(e.get("veces_preparado", 0) for e in estados.values())
    tiempos_listo = [
        (datetime.fromisoformat(e["listo_en"]) - datetime.fromisoformat(e["recibido_en"])).total_seconds()
        for e in estados.values() if e.get("listo_en")]

    print(f"""
  Peticiones HTTP enviadas ........ {len(filas)}
    202 nuevo ..................... {cuenta.get('nuevo', 0)}
    200 repetido .................. {cuenta.get('repetido', 0)}
    timeout / sin conexión ........ {cuenta.get('timeout', 0)} / {cuenta.get('sin_conexion', 0)}
    otros ......................... {sum(v for k, v in cuenta.items() if k not in ('nuevo', 'repetido', 'timeout', 'sin_conexion'))}
  Reparto entre cajeros ........... {', '.join(f'{k}: {v}' for k, v in sorted(reparto.items())) or '-'}
  Clientes que se quedaron sin respuesta: {sin_respuesta}
  Tiempo de respuesta p50 / p95 ... {percentil(latencias, 50)} / {percentil(latencias, 95)} ms
  Pedidos por segundo aceptados ... {round(len(envios) / duracion, 1)}
  Pedidos LISTO ................... {listos} de {len(pedidos)}
  Tiempo hasta LISTO p50 / p95 .... {percentil(tiempos_listo, 50)} / {percentil(tiempos_listo, 95)} s
  Bebidas preparadas .............. {preparaciones} (deberían ser {len(pedidos)})
  >>> Pedidos preparados 2+ veces . {dobles}   {'OK' if dobles == 0 else '¡DUPLICADOS!'}
""")

    os.makedirs(args.carpeta, exist_ok=True)
    with open(os.path.join(args.carpeta, f"{args.corrida}.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(filas[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(filas)

    fila = {  # columnas de la plantilla del curso + las nuestras
        "run_id": args.corrida, "fecha": datetime.now().isoformat(timespec="seconds"),
        "configuracion": args.etiqueta, "workers": args.baristas, "solicitudes": len(filas),
        "exito": len(envios) - sin_respuesta, "error": sin_respuesta,
        "latencia_ms": percentil(latencias, 95), "throughput": round(len(envios) / duracion, 1),
        "observaciones": args.nota,
        "p50_ms": percentil(latencias, 50), "nuevos_202": cuenta.get("nuevo", 0),
        "repetidos_200": cuenta.get("repetido", 0), "timeouts": cuenta.get("timeout", 0),
        "pedidos": len(pedidos), "listos": listos, "preparaciones": preparaciones,
        "preparados_2_veces": dobles,
        "listo_p50_s": percentil(tiempos_listo, 50), "listo_p95_s": percentil(tiempos_listo, 95),
    }
    nuevo = not os.path.exists(args.bitacora) or os.path.getsize(args.bitacora) == 0
    with open(args.bitacora, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(fila), lineterminator="\n")
        if nuevo:
            w.writeheader()
        w.writerow(fila)


if __name__ == "__main__":
    a = argparse.ArgumentParser(description="Ráfaga de pedidos para CaféNube")
    a.add_argument("--url", default="http://lb:8080", help="una o varias separadas por coma")
    a.add_argument("--pedidos", type=int, default=200)
    a.add_argument("--repetidos", type=float, default=0.1, help="fracción de reenvíos a propósito")
    a.add_argument("--concurrencia", type=int, default=50)
    a.add_argument("--timeout", type=float, default=2.0, help="segundos antes de rendirse y reintentar")
    a.add_argument("--reintentos", type=int, default=2)
    a.add_argument("--semilla", type=int, default=42)
    a.add_argument("--esperar", type=float, default=90, help="segundos máximos esperando LISTO")
    a.add_argument("--borrar", action="store_true", help="vaciar la libreta antes")
    a.add_argument("--etiqueta", default="pico")
    a.add_argument("--baristas", default="")
    a.add_argument("--nota", default="")
    a.add_argument("--corrida", default=None)
    a.add_argument("--carpeta", default="experiments/corridas")
    a.add_argument("--bitacora", default="experiments/bitacora.csv")
    args = a.parse_args()
    args.corrida = args.corrida or f"{args.etiqueta}-{datetime.now():%Y%m%d-%H%M%S}"
    asyncio.run(main(args))
