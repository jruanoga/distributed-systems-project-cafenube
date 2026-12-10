"""Muestra la bitácora como tabla. Uso: python3 scripts/tabla.py [etiqueta ...]"""

import csv
import sys

COLUMNAS = [("configuracion", 18), ("workers", 10), ("throughput", 10), ("p50_ms", 8),
            ("latencia_ms", 11), ("listo_p50_s", 11), ("timeouts", 8), ("preparados_2_veces", 18)]
TITULOS = {"workers": "baristas", "throughput": "pedidos/s", "latencia_ms": "p95_ms"}

filtro = sys.argv[1:]
filas = [f for f in csv.DictReader(open("experiments/bitacora.csv"))
         if not filtro or f["configuracion"] in filtro]
print("  ".join(TITULOS.get(c, c).ljust(w) for c, w in COLUMNAS))
for f in filas:
    print("  ".join(str(f.get(c, "")).ljust(w) for c, w in COLUMNAS))
