# CaféNube — pedidos repetidos durante un pico

**Escenario 02 · JERG** · Python · FastAPI + Redis + Nginx · Docker Compose

> Instrucciones originales del curso: [`README-base.md`](README-base.md)

## El problema

CaféNube recibe muchos pedidos digitales a la vez. Si la app tarda en contestar, el
cliente vuelve a intentar. Riesgo: **preparar el mismo pedido dos veces**. Pero si dos
personas piden lo mismo, sí son dos pedidos. El sistema tiene que distinguir ambos casos
y permitir consultar en qué va cada pedido.

Fuera de alcance: pagos, inventario, facturación y entrega física.

## La idea, con un ejemplo

Una cafetería con **dos cajeros** y **una libreta compartida**:

| En la cafetería | En el sistema |
| --- | --- |
| El cliente escribe un número en un papelito antes de formarse | `pedido_id` (UUID) que genera el cliente |
| Cajeros | `api-1` y `api-2` (FastAPI) |
| Gerente que manda a cada cliente con un cajero | `lb` (Nginx) |
| Libreta compartida + fila de pendientes | Redis |
| Baristas | `barista` (workers) |

**La regla:** si llega un papelito que ya está en la libreta, el cajero dice "ya te
anoté" y no lo anota otra vez. Así, aunque el cliente repita o cambie de cajero, el café
se prepara **una sola vez**.

```
cliente ──► lb ──► api-1 ─┐
              └──► api-2 ─┴──► redis (libreta + fila) ◄── barista × 2
```

## Cómo responde

| Caso | Respuesta |
| --- | --- |
| Pedido nuevo | `202 nuevo` — anotado y en la fila |
| Mismo `pedido_id`, mismo contenido (reintento) | `200 repetido` — no se anota otra vez |
| Mismo contenido, otro `pedido_id` (otra persona) | `202 nuevo` — es otro pedido |
| Mismo `pedido_id`, otro contenido | `409 conflicto` |
| Datos inválidos | `422` |
| Redis caído | `503` — "no sé si quedó anotado, reintenta con el mismo id" |

Estado de un pedido: `GET /pedidos/{id}` → `RECIBIDO` → `PREPARANDO` → `LISTO`.
Detalle en [`architecture.md`](architecture.md).

## Cómo ejecutarlo

Requisito: Docker Desktop abierto. En una terminal, dentro de la carpeta del proyecto:

```bash
make up                # levanta todo
make demo-recorrido    # la regla paso a paso
make test              # pruebas automáticas
make logs              # (en otra terminal) ver qué pasa en vivo
make down              # apagar
```

## Demostraciones

| Comando | Qué pasa | Qué deberías ver |
| --- | --- | --- |
| `make demo-recorrido` | Un pedido enviado 3 veces, uno gemelo y uno con conflicto | 202, 200, 200, 202, 409 y `veces_preparado = 1` |
| `make demo-pico` | 200 pedidos al mismo tiempo, 20 reenviados a propósito | 200 nuevos, 20 repetidos, **0 duplicados** |
| `make demo-lenta` | **Fallo:** api-1 anota pero tarda 3 s; el cliente se cansa a los 2 s y reintenta | Muchos timeouts, todos se resuelven, **0 duplicados** |
| `make demo-sin-regla` | **El mismo fallo pero sin la regla** | **Pedidos preparados dos veces** |
| `make demo-caida` | Se mata el proceso central vs se matan las dos APIs | El central **olvida** los pedidos; el distribuido no |
| `make demo-comparar` | Mismo pico contra centralizado y distribuido | Velocidad parecida (depende de la máquina) |
| `make demo-escalar` | 1, 2, 4, 8 baristas; 1 vs 2 cajeros | Más baristas sí ayudan; más cajeros en la misma máquina no |

Los resultados se guardan en `experiments/bitacora.csv`. Para verlos como tabla: `make tabla`.

## ¿Conviene distribuirlo?

Comparado contra **un solo proceso** que hace todo y guarda los pedidos en memoria
(`central`):

- **Cuesta:** más saltos por la red. En mi Mac la velocidad fue casi igual; en una
  máquina más chica el proceso único contestó hasta 2 veces más rápido.
- **Gana:** si se cae el proceso único, olvida los pedidos que ya había confirmado, y
  cuando los clientes reintentan se preparan otra vez. Con la libreta en Redis, puede
  caerse cualquier API y nada se olvida.
- **Escala lo que importa:** el cuello de botella es preparar, no recibir. Agregar
  baristas reduce el tiempo de espera. Agregar cajeros en la misma computadora no
  aceptó más pedidos, porque comparten el mismo procesador.

Números y razonamiento: [`decisions/0001-la-regla-y-la-alternativa-centralizada.md`](decisions/0001-la-regla-y-la-alternativa-centralizada.md).

## Límites

- **Redis es un punto único de falla:** si se cae, no se aceptan pedidos (contesta 503).
- **La regla depende del cliente:** si el cliente inventa un `pedido_id` nuevo en cada
  intento, el sistema no puede saber que es el mismo pedido.
- **Si un barista muere** a mitad de un pedido, ese pedido se queda en `PREPARANDO`
  (no implementamos recuperación).
- **Los interruptores de demo** (`/admin/config`) no tienen contraseña: es un prototipo.

## Archivos

```
src/cafenube/   api.py (cajero) · libreta.py (Redis/memoria + la regla) · barista.py · menu.py
loadgen/        rafaga.py (muchos clientes a la vez) · recorrido.py (paso a paso)
scripts/        demo.sh (las demostraciones) · tabla.py
tests/          pruebas automáticas + test-plan.md
decisions/      por qué se diseñó así
experiments/    bitácora de resultados
```

Temas del curso en el proyecto: [`CONCEPTOS-DE-CLASE.md`](CONCEPTOS-DE-CLASE.md) ·
Guía para estudiarlo y explicarlo: [`GUIA-PASO-A-PASO.md`](GUIA-PASO-A-PASO.md) ·
Uso de IA: [`AI_USAGE.md`](AI_USAGE.md)
