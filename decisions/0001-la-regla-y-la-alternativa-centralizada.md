# Decisión 0001: el papelito, la libreta compartida y por qué no un solo proceso

- Fecha: 2026-12-10
- Estado: aceptada

## Contexto
Durante un pico el sistema tarda, el cliente reintenta, y el reintento puede llegar al
otro cajero. Hay que evitar preparar el mismo pedido dos veces sin rechazar a dos
personas que piden lo mismo.

## Alternativa centralizada razonable
Un solo proceso (`central`) que recibe los pedidos, los guarda en un diccionario en
memoria y tiene los baristas adentro. Usa la misma regla, porque dentro de un proceso
revisar y anotar no se interrumpe.

## Opciones consideradas
1. **Detectar duplicados por contenido** ("mismo café, misma sucursal, hace poco"). No:
   dos personas pueden pedir lo mismo al mismo tiempo.
2. **Que el servidor invente el número de pedido.** No: si la respuesta se pierde, el
   cliente nunca supo su número y su reintento parece un pedido nuevo.
3. **Que el cliente invente el `pedido_id` antes de enviar y lo repita al reintentar,
   y revisarlo en un solo paso en una libreta compartida (Redis).** Elegida.

## Evidencia
Corrida de referencia en una máquina de 2 núcleos (sin Docker). Repítela con las demos:
tus números van a ser distintos, pero la tendencia debe ser la misma.

**¿La regla sirve?** (`make demo-lenta` vs `make demo-sin-regla`, 100 pedidos, api-1 tarda 3 s)

| | Timeouts del cliente | Bebidas preparadas | Pedidos preparados 2 veces |
| --- | --- | --- | --- |
| Con la regla | 55 | 100 | **0** |
| Sin la regla | 50 | 150 | **50** |

**¿Quién recuerda los pedidos?** (`make demo-caida`: 100 pedidos, se mata el proceso y se reenvían)

| | Respuesta al reenvío | Significado |
| --- | --- | --- |
| Centralizado | 100 × `202 nuevo` | Los olvidó: se prepararían otra vez |
| Distribuido (mueren las 2 APIs) | 110 × `200 repetido` | Nada se perdió |

**¿Quién contesta más rápido?** (`make demo-comparar`, 300 pedidos, 100 a la vez, 3 corridas)

| | Pedidos/s | Respuesta p50 | Respuesta p95 |
| --- | --- | --- | --- |
| Centralizado | 608–956 | 66–107 ms | 251–407 ms |
| Distribuido | 357–412 | 143–190 ms | 548–711 ms |

**¿Más nodos ayudan?** (`make demo-escalar`)

| Baristas | 1 | 2 | 4 | 8 |
| --- | --- | --- | --- | --- |
| Tiempo hasta LISTO (p50) | 32.2 s | 16.8 s | 8.1 s | 4.0 s |

| Cajeros (misma máquina) | Pedidos/s aceptados |
| --- | --- |
| 1 | 282–501 |
| 2 | 276–364 |

## Decisión y justificación
- Se usa el `pedido_id` del cliente + la revisión en un solo paso en Redis.
- Se responde `202` en cuanto el pedido está anotado. Preparar es aparte, y el estado se
  consulta con `GET /pedidos/{id}`. Así el cliente no espera a que el café esté listo.
- **Se elige distribuido aunque sea más lento para contestar**, porque lo que el
  escenario pide es no duplicar pedidos, y el proceso único los duplica en cuanto se
  reinicia. Además permite agregar baristas, que es donde está el cuello de botella.

## Consecuencias y límites
- Cada pedido cruza más procesos por la red: 1.5–2 veces más tiempo de respuesta.
- Redis queda como punto único de falla; si se cae, no se aceptan pedidos.
- Más cajeros en la misma máquina no dan más capacidad, porque comparten el procesador.
  Sólo ayudarían en máquinas distintas, y entonces el siguiente límite sería Redis.
- Más baristas ayudan hasta que la fila se vacía más rápido de lo que llegan pedidos;
  después de eso, sólo cuestan.
