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

### 1. Requisitos
- Docker Desktop (o Docker Engine con Compose v2) abierto.
- `make` y `bash`. En macOS y Linux ya vienen. En Windows, usa el Dev Container de
  Python del curso o WSL.
- Puertos libres en tu computadora: 8080, 8081, 8091 y 8092.
- No hace falta instalar Python: todo corre dentro de contenedores.

### 2. Preparar y levantar
```bash
make up              # construye las imágenes y levanta redis, api-1, api-2, lb y 2 baristas
docker compose ps    # deben verse 7 servicios; redis, api-1 y api-2 en "healthy"
```

### 3. Ejecutar las pruebas
```bash
make test            # 16 pruebas automáticas; al final debe decir "16 passed"
```
Las pruebas están en `tests/`; qué cubre cada una, en [`tests/test-plan.md`](tests/test-plan.md).

### 4. Ver el sistema funcionando
```bash
make demo-recorrido  # la regla paso a paso (operación normal)
make demo-lenta      # fallo controlado: 0 pedidos duplicados
make demo-sin-regla  # el mismo fallo sin la regla: hay duplicados
make logs            # (en otra terminal) qué hace cada proceso en vivo
```

### 5. Dónde quedan los resultados
- `experiments/bitacora.csv`: una fila por corrida (`make tabla` la muestra como tabla).
- `experiments/corridas/<run_id>.csv`: el detalle de cada petición de esa corrida.
- Corridas elegidas para la entrega y sus condiciones: [`experiments/README.md`](experiments/README.md).

### 6. Limpiar
```bash
make down            # apaga todo; conserva los pedidos guardados en Redis
make limpiar         # apaga todo y borra los datos de Redis
```
Para empezar las mediciones desde cero, borra también `experiments/bitacora.csv` y
`experiments/corridas/*.csv`; se vuelven a crear con la siguiente demo.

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

- **Redis es un punto único de falla.** Si se cae, las APIs contestan `503` ("no sé si
  quedó anotado") y los baristas esperan y reintentan cada segundo. Los pedidos ya
  anotados no se pierden: Redis los guarda en disco (`appendonly`; en el peor caso
  se perdería alrededor del último segundo). Cuando Redis vuelve, el cliente reintenta
  con el mismo `pedido_id` y recibe `200` si ya estaba o `202` si no; nunca se duplica.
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
