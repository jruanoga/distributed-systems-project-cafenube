# Conceptos del curso en CaféNube

Dónde aparece en este proyecto cada tema de las sesiones 01 a 09, y cómo comprobarlo.

| Sesión | Tema | Dónde está en CaféNube | Cómo se ve |
| --- | --- | --- | --- |
| 01 | Fundamentos: procesos que se comunican por red | 7 contenedores separados: `lb`, `api-1`, `api-2`, `redis`, 2 `barista` | `docker compose ps` |
| 02 | Arquitecturas: síncrono vs asíncrono, aceptar ≠ terminar | `POST /pedidos` contesta `202` cuando el pedido se **anota**; prepararlo es asíncrono y se consulta con `GET /pedidos/{id}` (`RECIBIDO → PREPARANDO → LISTO`) | `make demo-recorrido` |
| 03 | Contratos remotos: un timeout deja el resultado **incierto** | Contrato en `architecture.md`. Un timeout o un `503` significa "no sé si se anotó"; el cliente reintenta con el **mismo** `pedido_id` (clave de idempotencia generada por el cliente) | `make demo-lenta`: 14 clientes se rindieron y aun así su pedido estaba anotado |
| 04 | Descubrimiento: nombres en lugar de IPs | La API usa `redis://redis:6379`; Nginx usa `api-1:8000` y `api-2:8000`. Los resuelve el DNS de Docker Compose | `docker compose exec api-1 getent hosts redis` |
| 05 | Consistencia y concurrencia: leer-validar-escribir como una sola operación | Script Lua `ANOTAR_CON_REGLA` en `libreta.py`: revisar y anotar en un solo paso, aunque lleguen de dos APIs a la vez. Equivale al `Lock` de la sesión 05, pero entre procesos | `tests/test_concurrencia.py`: 50 envíos simultáneos → 1 nuevo |
| 06 | Mensajería y procesamiento: fila de trabajos, reintentos acotados, no repetir efectos | Fila `cafenube:fila` en Redis; los baristas consumen. El cliente reintenta **solo** fallas transitorias (timeout, sin conexión, `503`), máximo 2 veces, y nunca un `409` ni un `422`. La deduplicación con Lua es la misma idea de la sesión 06 | `make demo-sin-regla`: sin deduplicar, 57 efectos repetidos |
| 07 | Balanceo de carga: reparto por nodo y p95 | Nginx alterna entre `api-1` y `api-2`. La ráfaga imprime el reparto por cajero y la latencia p50 / p95 | Línea "Reparto entre cajeros" de `make demo-pico` |
| 08 | Alta disponibilidad: salud, dependencias y fallas | `GET /salud` responde OK sólo si la API **y** Redis responden (*readiness*). Compose no arranca las APIs hasta que Redis está sano, ni el `lb` hasta que las APIs lo están. Si muere una API, la otra sigue; Redis guarda en disco (`appendonly`) | `make demo-caida` |
| 09 | Paralelismo: speedup y eficiencia | Los baristas trabajan en paralelo sobre pedidos independientes. Speedup = T1 / Tp; eficiencia = speedup / p | `make demo-escalar` (tabla abajo) |

## Sesión 09 con mis números (`make demo-escalar`)

Tiempo hasta LISTO (p50) con 300 pedidos:

| Baristas (p) | Tiempo | Speedup T1/Tp | Eficiencia S/p |
| --- | --- | --- | --- |
| 1 | 33.7 s | 1.00 | 1.00 |
| 2 | 16.5 s | 2.04 | 1.02 |
| 4 | 8.4 s | 4.01 | 1.00 |
| 8 | 4.1 s | 8.22 | 1.03 |

La eficiencia sale casi perfecta (≈ 1) porque cada pedido es independiente y "preparar"
es esperar, no usar CPU: los baristas no compiten por nada. Con trabajo real de CPU, o
cuando la fila se vacía más rápido de lo que llegan pedidos, la eficiencia bajaría.

Con los cajeros pasa lo contrario. Con 1 cajero, el promedio fue 624 pedidos/s; con 2,
482 pedidos/s. No hay speedup: comparten la misma computadora y recibir no es el cuello
de botella.

## Lo que NO cubre (límites conocidos)

- **06:** no hay *dead-letter*. Si un barista muere a mitad de un pedido, éste se queda
  en `PREPARANDO`.
- **08:** Redis es un punto único de falla (sin réplica), y los logs no llevan un
  `request_id` para seguir una petición entre procesos.
- **03:** no hay endpoint para cancelar un pedido.
