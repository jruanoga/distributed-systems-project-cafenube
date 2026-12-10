#!/usr/bin/env bash
# Demostraciones de CaféNube. Antes: make up
#
#   recorrido  la regla paso a paso, un pedido a la vez
#   pico       200 pedidos al mismo tiempo, 10 % reenviados a propósito
#   lenta      api-1 tarda 3 s en contestar -> los clientes reintentan -> 0 duplicados
#   sin-regla  lo mismo pero SIN la regla -> se preparan pedidos dos veces
#   caida      matar el proceso central vs matar las dos APIs: ¿quién olvida pedidos?
#   comparar   mismo pico contra el centralizado y el distribuido (3 veces cada uno)
#   escalar    ¿más nodos ayudan? 1/2/4/8 baristas y 1 vs 2 cajeros
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

titulo() { printf '\n\033[1m=== %s ===\033[0m\n' "$*"; }

# Corre la ráfaga dentro de la red de Docker y trae los resultados a ./experiments
rafaga() {
  local nombre="cafenube-cliente-$$-$RANDOM" estado=0 tmp
  docker compose --profile herramientas run --name "$nombre" cliente \
    python -m loadgen.rafaga --carpeta /app/experiments/corridas \
    --bitacora /app/experiments/bitacora.csv "$@" || estado=$?
  tmp="$(mktemp -d)"
  if docker cp "$nombre:/app/experiments/." "$tmp/" >/dev/null 2>&1; then
    mkdir -p experiments/corridas
    cp "$tmp"/corridas/*.csv experiments/corridas/ 2>/dev/null || true
    if [[ -s experiments/bitacora.csv ]]; then
      tail -n +2 "$tmp/bitacora.csv" >> experiments/bitacora.csv
    else
      cp "$tmp/bitacora.csv" experiments/bitacora.csv
    fi
  fi
  rm -rf "$tmp"; docker rm "$nombre" >/dev/null 2>&1 || true
  return "$estado"
}

# Cambia los interruptores de una API: config api-1 '{"idempotencia": false, "demora_ms": 3000}'
config() {
  echo ">> $1: $2"
  docker compose exec -T "$1" python -c '
import sys, urllib.request as u
u.urlopen(u.Request("http://localhost:8000/admin/config", data=sys.argv[1].encode(),
                    headers={"Content-Type": "application/json"}))' "$2"
}
normal() { config api-1 '{}' >/dev/null; config api-2 '{}' >/dev/null; }

case "${1:-}" in
  recorrido)
    titulo "La regla paso a paso"
    docker compose --profile herramientas run --rm cliente python -m loadgen.recorrido
    ;;

  pico)
    titulo "Pico: 200 pedidos + 20 reenvíos, 50 a la vez"
    normal
    rafaga --borrar --etiqueta pico --baristas "${BARISTAS:-2}"
    ;;

  lenta)
    titulo "Cajero lento CON la regla: api-1 anota pero tarda 3 s en contestar"
    echo "   El cliente se cansa a los 2 s y reintenta con el MISMO pedido_id en api-2."
    normal; config api-1 '{"demora_ms": 3000}'
    rafaga --borrar --pedidos 100 --etiqueta lenta --baristas "${BARISTAS:-2}" \
      --nota "api-1 +3 s, con regla" || true
    normal
    ;;

  sin-regla)
    titulo "Cajero lento SIN la regla: ¿qué pasa si no revisamos el pedido_id?"
    config api-1 '{"idempotencia": false, "demora_ms": 3000}'
    config api-2 '{"idempotencia": false}'
    rafaga --borrar --pedidos 100 --etiqueta sin-regla --baristas "${BARISTAS:-2}" \
      --nota "api-1 +3 s, SIN regla" || true
    normal; echo ">> Regla activada otra vez en las dos APIs"
    ;;

  caida)
    titulo "A) CENTRALIZADO: mando pedidos, mato el proceso y los vuelvo a mandar"
    docker compose --profile central up -d --wait central >/dev/null
    c="caida-central-$(date +%H%M%S)"
    rafaga --url http://central:8000 --borrar --pedidos 100 --esperar 0 --corrida "$c" \
      --etiqueta caida-central --nota "envio" >/dev/null && echo ">> 100 pedidos enviados y confirmados"
    docker compose --profile central kill central >/dev/null; echo ">> proceso central MUERTO (kill)"
    docker compose --profile central up -d --wait central >/dev/null; echo ">> proceso central reiniciado"
    echo ">> Reenvío los mismos 100 pedidos. Si salen como '202 nuevo', los OLVIDÓ:"
    rafaga --url http://central:8000 --pedidos 100 --esperar 0 --corrida "$c" \
      --etiqueta caida-central --nota "reenvio tras matar" | grep -E "202|200"

    titulo "B) DISTRIBUIDO: mando pedidos, mato LAS DOS APIs y los vuelvo a mandar"
    d="caida-dist-$(date +%H%M%S)"
    rafaga --borrar --pedidos 100 --esperar 0 --corrida "$d" --etiqueta caida-distribuido \
      --nota "envio" >/dev/null && echo ">> 100 pedidos enviados y confirmados"
    docker compose kill api-1 api-2 >/dev/null; echo ">> api-1 y api-2 MUERTAS (los baristas siguen)"
    docker compose up -d --wait api-1 api-2 >/dev/null; docker compose restart lb >/dev/null
    echo ">> APIs reiniciadas. Reenvío los mismos 100 pedidos (deben salir '200 repetido'):"
    rafaga --pedidos 100 --corrida "$d" --etiqueta caida-distribuido \
      --nota "reenvio tras matar" | grep -E "202|200|2\+ veces"
    ;;

  comparar)
    titulo "Centralizado (1 proceso) vs distribuido (2 APIs + Redis), mismo pico, 3 veces"
    docker compose --profile central up -d --wait central >/dev/null; normal
    for i in 1 2 3; do
      rafaga --url http://central:8000 --borrar --pedidos 300 --concurrencia 100 \
        --etiqueta centralizado --baristas "${BARISTAS:-2}" --nota "corrida $i" >/dev/null
      rafaga --borrar --pedidos 300 --concurrencia 100 \
        --etiqueta distribuido --baristas "${BARISTAS:-2}" --nota "corrida $i" >/dev/null
      echo ">> corrida $i lista"
    done
    python3 scripts/tabla.py centralizado distribuido 2>/dev/null || \
      echo ">> Resultados en experiments/bitacora.csv"
    ;;

  escalar)
    titulo "A) Más BARISTAS: 1, 2, 4, 8 (¿baja el tiempo hasta LISTO?)"
    normal
    for b in 1 2 4 8; do
      docker compose up -d --no-recreate --scale barista="$b" barista >/dev/null; sleep 3
      rafaga --borrar --pedidos 300 --concurrencia 100 --esperar 300 \
        --etiqueta escalar-baristas --baristas "$b" --nota "$b baristas" >/dev/null
      echo ">> $b baristas listo"
    done
    docker compose up -d --no-recreate --scale barista="${BARISTAS:-2}" barista >/dev/null

    titulo "B) Más CAJEROS: 1 vs 2 APIs en la misma máquina (¿se aceptan más pedidos?)"
    for i in 1 2 3; do
      rafaga --url http://api-1:8000 --borrar --pedidos 300 --concurrencia 150 --esperar 0 \
        --etiqueta escalar-cajeros --baristas "1 cajero" --nota "corrida $i" >/dev/null
      rafaga --url http://api-1:8000,http://api-2:8000 --borrar --pedidos 300 --concurrencia 150 \
        --esperar 0 --etiqueta escalar-cajeros --baristas "2 cajeros" --nota "corrida $i" >/dev/null
      echo ">> corrida $i lista"
    done
    python3 scripts/tabla.py escalar-baristas escalar-cajeros 2>/dev/null || \
      echo ">> Resultados en experiments/bitacora.csv"
    ;;

  *)
    sed -n '2,11p' "$0"; exit 2 ;;
esac
