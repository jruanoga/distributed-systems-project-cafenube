# Plan de pruebas

| Escenario | Preparación | Acción | Resultado esperado | Evidencia |
| --- | --- | --- | --- | --- |
| Operación normal | `make up` | `make demo-recorrido`, `make demo-pico` | 202 al anotar, 200 al repetir, todo LISTO, 0 duplicados | `test_pedidos.py`, bitácora |
| Error conocido | — | id inválido, sucursal o bebida inexistente, cantidad 0; mismo id con otro contenido | 422; 409 | `test_datos_invalidos_422`, `test_mismo_id_otro_contenido_409` |
| Concurrencia | Libreta vacía | 50 envíos del mismo pedido a la vez desde 2 cajeros | 1 nuevo, 49 repetidos | `test_concurrencia.py` (memoria y Redis) |
| Fallo controlado: respuesta lenta | api-1 tarda 3 s | `make demo-lenta` | Timeouts, reintentos, 0 duplicados | bitácora: `timeouts`, `preparados_2_veces` |
| Fallo sin protección | Regla apagada | `make demo-sin-regla` | Hay pedidos preparados 2 veces | bitácora, `test_sin_la_regla_se_prepara_dos_veces` |
| Fallo controlado: caída | — | `make demo-caida` | El central olvida; el distribuido no | Salida del demo |
| Alternativa centralizada | — | `make demo-comparar`, `make demo-escalar` | Central más rápido; baristas escalan; cajeros no | bitácora, `decisions/0001` |

## Reproducibilidad
- Entorno: Docker Compose; `python:3.12-slim`, versiones fijas en `requirements.txt`;
  `redis:7.4-alpine`; `nginx:1.27-alpine`.
- Datos inventados: 6 bebidas y 3 sucursales (`src/cafenube/menu.py`); los pedidos se
  generan con `--semilla 42`.
- Comandos: `make up`, `make test`, `make demo-<nombre>`.
- Limpiar: cada demo usa `--borrar`; `make limpiar` borra también los datos de Redis.
