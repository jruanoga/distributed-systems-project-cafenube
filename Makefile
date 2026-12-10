.PHONY: up down limpiar logs test tabla demo-%

up:         ## Levanta redis, api-1, api-2, lb (:8080) y 2 baristas
	docker compose up -d --build --wait

down:       ## Apaga todo (la libreta de Redis se conserva)
	docker compose --profile central --profile herramientas down --remove-orphans

limpiar:    ## Apaga todo y borra la libreta de Redis
	docker compose --profile central --profile herramientas down --volumes --remove-orphans

logs:       ## Ver lo que pasa en vivo
	docker compose logs -f --tail=20

test:       ## Pruebas automáticas
	docker compose up -d --wait redis
	docker compose --profile herramientas run --rm --build \
	  -e TEST_REDIS_URL=redis://redis:6379/15 cliente pytest -q tests

tabla:      ## Ver experiments/bitacora.csv como tabla
	python3 scripts/tabla.py

demo-%:     ## make demo-recorrido | pico | lenta | sin-regla | caida | comparar | escalar
	scripts/demo.sh $*
