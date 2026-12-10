"""La regla paso a paso, un pedido a la vez.

python -m loadgen.recorrido --url http://lb:8080
"""

import argparse
import json
import time
import uuid

import httpx


def paso(titulo, r):
    b = r.json()
    print(f"\n{titulo}\n   HTTP {r.status_code}  (atendió: {r.headers.get('X-Atendido-Por')})")
    print("   " + json.dumps({k: b[k] for k in ("resultado", "estado", "veces_preparado",
                                               "repeticiones", "error") if k in b},
                              ensure_ascii=False))


a = argparse.ArgumentParser()
a.add_argument("--url", default="http://lb:8080")
url = a.parse_args().url

pedido = {"pedido_id": str(uuid.uuid4()), "sucursal": "centro",
          "bebidas": [{"bebida": "latte", "cantidad": 2}, {"bebida": "espresso", "cantidad": 1}]}

with httpx.Client(base_url=url, timeout=10) as c:
    print("El cliente inventa su pedido_id ANTES de enviar:", pedido["pedido_id"])
    paso("1) Envío el pedido", c.post("/pedidos", json=pedido))
    paso("2) Lo envío OTRA VEZ, igualito (doble clic)", c.post("/pedidos", json=pedido))
    desordenado = {**pedido, "bebidas": pedido["bebidas"][::-1]}
    paso("3) Otra vez, con las bebidas en otro orden (es el mismo pedido)", c.post("/pedidos", json=desordenado))
    otro = {**pedido, "pedido_id": str(uuid.uuid4())}
    paso("4) Mismo contenido pero pedido_id NUEVO (otra persona pide lo mismo)", c.post("/pedidos", json=otro))
    cambiado = {**pedido, "bebidas": [{"bebida": "chai", "cantidad": 1}]}
    paso("5) Mismo pedido_id pero OTRO contenido (error del cliente)", c.post("/pedidos", json=cambiado))
    print("\nEsperando a que el barista lo prepare...")
    for _ in range(60):
        if c.get(f"/pedidos/{pedido['pedido_id']}").json()["estado"] == "LISTO":
            break
        time.sleep(0.5)
    paso("6) Consulto el pedido original", c.get(f"/pedidos/{pedido['pedido_id']}"))
    print("\n   veces_preparado = 1 aunque se envió 3 veces.")
