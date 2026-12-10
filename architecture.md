# Arquitectura

```mermaid
flowchart LR
    cliente["Cliente<br/>(inventa pedido_id)"] -->|HTTP :8080| lb["lb<br/>Nginx"]
    lb -->|HTTP :8000| api1["api-1"]
    lb -->|HTTP :8000| api2["api-2"]
    api1 -->|anotar con la regla| redis[("redis<br/>libreta + fila")]
    api2 -->|anotar con la regla| redis
    redis -->|siguiente de la fila| b1["barista"]
    redis -->|siguiente de la fila| b2["barista"]
```

Cada caja es un **proceso separado** (un contenedor) y se comunican **por la red**.
La alternativa centralizada (`central`) es un solo proceso que hace todo y guarda en memoria.

## La operación remota: `POST /pedidos`

**Entrada**

```json
{
  "pedido_id": "3f1c2a8e-…",
  "sucursal": "centro",
  "bebidas": [ {"bebida": "latte", "cantidad": 2} ]
}
```

- `pedido_id`: UUID que el cliente inventa **antes** de enviar y **repite** si reintenta.
- `sucursal`: `centro`, `norte` o `sur`.
- `bebidas`: de 1 a 10; `bebida` debe existir en `GET /menu`; `cantidad` de 1 a 10.

**Salidas**

| Código | Significado | ¿Quedó anotado? |
| --- | --- | --- |
| `202` | `nuevo` | Sí |
| `200` | `repetido`: ya estaba, no se anota otra vez | Sí, una sola vez |
| `409` | `conflicto`: ese id ya existe con otro contenido | Sólo el original |
| `422` | datos inválidos | No |
| `503` | Redis no respondió | **No se sabe**: reintentar con el mismo id |
| timeout | el cliente no recibió respuesta | **No se sabe**: reintentar con el mismo id |

Cada respuesta trae la cabecera `X-Atendido-Por` con el cajero que la atendió.

**Consulta:** `GET /pedidos/{id}` devuelve `estado`, `recibido_por`, `preparado_por`,
`veces_preparado` y `repeticiones`, o `404` si nunca se anotó.

## Recorrido de un pedido

1. El cliente arma su pedido con un `pedido_id` nuevo y lo manda a `lb:8080`.
2. Nginx lo pasa a `api-1` o `api-2`, alternando.
3. La API valida los datos y calcula la **huella**: un resumen del contenido, para
   saber si un reintento trae lo mismo.
4. La API le pide a Redis, **en un solo paso** (script Lua): "si no existe este
   `pedido_id`, anótalo y fórmalo en la fila". Redis contesta `nuevo`, `repetido` o
   `conflicto`.
5. La API responde `202`, `200` o `409`. El cliente ya sabe que su pedido fue aceptado,
   aunque todavía no esté preparado.
6. Un barista saca el pedido de la fila, lo marca `PREPARANDO`, espera el tiempo de las
   bebidas y lo marca `LISTO`.

**¿Por qué en un solo paso?** Si fuera "revisar" y luego "anotar", las dos APIs podrían
revisar al mismo tiempo, ver las dos "no existe" y anotarlo dos veces. Redis ejecuta los
scripts de uno en uno, así que eso no puede pasar.

## Cómo se encuentran los procesos

Docker Compose crea una red con DNS: cada servicio se llama como en `compose.yaml`. La
API se conecta a `redis://redis:6379` usando el **nombre**, no una IP. Nginx encuentra
a `api-1` y `api-2` igual. Los baristas no conocen a las APIs: sólo leen la fila de Redis.

Puertos que se pueden usar desde tu computadora: `8080` (lb), `8091` (api-1),
`8092` (api-2) y `8081` (central).
