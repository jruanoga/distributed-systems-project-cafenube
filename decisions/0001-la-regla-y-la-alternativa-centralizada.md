# Decisión 0001: el papelito, la libreta compartida y por qué no un solo proceso

- Fecha: 2026-12-17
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
Mediciones en mi computadora (Mac, Docker Desktop), 10 de diciembre de 2026. Detalle en
`experiments/bitacora.csv`.

**¿La regla sirve?** (`make demo-lenta` vs `make demo-sin-regla`: 100 pedidos + 10 reenvíos, api-1 tarda 3 s)

| | Timeouts del cliente | Bebidas preparadas | Pedidos preparados 2 veces |
| --- | --- | --- | --- |
| Con la regla | 97 | 100 | **0** |
| Sin la regla | 96 | 192 | **57** |

Con la regla, 14 clientes se rindieron tras 3 intentos y aun así sus 100 pedidos estaban
anotados y LISTOS: un timeout no significa "no se anotó", significa "no sé".

**¿Quién recuerda los pedidos?** (`make demo-caida`: 100 pedidos + 10 reenvíos, se mata el proceso y se reenvían)

| | Reenvío: nuevos | Reenvío: repetidos | Significado |
| --- | --- | --- | --- |
| Centralizado | **100** | 10 | Los olvidó: se prepararían otra vez |
| Distribuido (mueren las 2 APIs) | **0** | 110 | Nada se perdió |

**¿Quién contesta más rápido?** (`make demo-comparar`: 300 pedidos, 100 a la vez, 3 corridas)

| | Pedidos/s | Respuesta p50 | Respuesta p95 |
| --- | --- | --- | --- |
| Centralizado | 572–985 | 69–118 ms | 244–346 ms |
| Distribuido | 572–914 | 73–114 ms | 240–360 ms |

En mi máquina la diferencia fue mínima (~5 % en la mejor corrida). En una máquina de
2 núcleos el centralizado fue 1.5–2 veces más rápido: el costo de distribuir depende del
hardware.

**¿Más nodos ayudan?** (`make demo-escalar`)

| Baristas | 1 | 2 | 4 | 8 |
| --- | --- | --- | --- | --- |
| Tiempo hasta LISTO (p50) | 33.7 s | 16.5 s | 8.4 s | 4.1 s |
| Pedidos/s aceptados | 885 | 924 | 926 | 924 |

| Cajeros (misma máquina) | Pedidos/s aceptados (3 corridas) |
| --- | --- |
| 1 | 327–967 (promedio 624) |
| 2 | 419–535 (promedio 482) |

## Decisión y justificación
- Se usa el `pedido_id` del cliente + la revisión en un solo paso en Redis.
- Se responde `202` en cuanto el pedido está anotado. Preparar es aparte, y el estado se
  consulta con `GET /pedidos/{id}`. Así el cliente no espera a que el café esté listo.
- **Se elige distribuido**: en mi máquina contesta casi igual de rápido, y el proceso
  único duplica pedidos en cuanto se reinicia, que es justo lo que el escenario pide
  evitar. Además permite agregar baristas, que es donde está el cuello de botella.

## Consecuencias y límites
- Cada pedido cruza más procesos por la red. En mi Mac casi no se notó; en una máquina
  de 2 núcleos fue 1.5–2 veces más tiempo de respuesta.
- Redis queda como punto único de falla; si se cae, no se aceptan pedidos.
- Más cajeros en la misma máquina no dan más capacidad, porque comparten el procesador.
  Sólo ayudarían en máquinas distintas, y entonces el siguiente límite sería Redis.
- Más baristas ayudan hasta que la fila se vacía más rápido de lo que llegan pedidos;
  después de eso, sólo cuestan.
