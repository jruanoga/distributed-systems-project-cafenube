# Experimentos

- `bitacora.csv`: una fila por ráfaga. Las primeras columnas son las de la plantilla del
  curso (`run_id`, `configuracion`, `workers`, `solicitudes`, `exito`, `error`,
  `latencia_ms` = p95, `throughput`, `observaciones`); luego vienen las nuestras.
- `corridas/<corrida>.csv`: una fila por petición HTTP (qué pedido, intento, qué
  cajero atendió, resultado, milisegundos). Se puede abrir en Excel.

Columnas que más importan:

| Columna | Qué es |
| --- | --- |
| `timeouts` | Peticiones donde el cliente se cansó de esperar y reintentó |
| `repetidos_200` | Veces que el sistema reconoció un reintento |
| `preparaciones` | Bebidas que se prepararon en total (debería ser igual a `pedidos`) |
| `preparados_2_veces` | Pedidos duplicados. **Con la regla debe ser 0** |
| `listo_p50_s` | Tiempo típico desde que se anota hasta que está LISTO |

Para verlas como tabla: `make tabla`.

La misma `--semilla` produce los mismos pedidos; lo que cambia entre corridas son los
tiempos. Por eso `demo-comparar` repite 3 veces.

## Corridas elegidas para la entrega

Todas son del 10 de diciembre de 2026, en mi Mac con Docker Desktop, con 2 baristas y
`ESCALA=0.01` (preparar es 100 veces más rápido que en la realidad). El `run_id` es la
primera columna de `bitacora.csv`, y su detalle está en `corridas/<run_id>.csv`.

| Qué demuestra | `configuracion` | Condiciones | Resultado |
| --- | --- | --- | --- |
| Operación normal | `pico` (`pico-20261210-190216`) | 200 pedidos + 20 reenvíos, 50 a la vez | 200 nuevos, 20 repetidos, 0 duplicados |
| Fallo con la regla | `lenta` (`lenta-20261210-190857`) | 100 + 10 reenvíos; api-1 tarda 3 s, timeout del cliente 2 s, 2 reintentos | 97 timeouts, 100 bebidas, 0 duplicados |
| Fallo sin la regla | `sin-regla` (`sin-regla-20261210-191153`) | Igual que `lenta`, con la idempotencia apagada | 96 timeouts, 192 bebidas, 57 duplicados |
| Caída | `caida-central`, `caida-distribuido` (2 filas cada una: envío y reenvío) | 100 + 10; se mata el proceso entre envío y reenvío | Reenvío: 100 nuevos (central) contra 0 nuevos (distribuido) |
| Velocidad | `centralizado`, `distribuido` (3 filas cada una) | 300 pedidos, 100 a la vez | 572–985 contra 572–914 pedidos/s |
| Escala | `escalar-baristas`, `escalar-cajeros` | 300 pedidos; 1/2/4/8 baristas; 1 vs 2 cajeros | LISTO de 33.7 s a 4.1 s; cajeros sin mejora |

Estos números son los mismos de `decisions/0001-la-regla-y-la-alternativa-centralizada.md`.
Si repites una demo, se agrega una fila nueva con otra fecha; los resultados exactos
cambian un poco, pero la tendencia se mantiene.
