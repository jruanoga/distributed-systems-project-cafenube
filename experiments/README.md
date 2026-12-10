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
