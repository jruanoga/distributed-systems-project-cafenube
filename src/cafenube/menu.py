"""Menú de prueba (datos inventados).

segundos = lo que tarda un barista en preparar UNA bebida.
ESCALA (variable de entorno) acelera todo para las demos: 0.01 = 100 veces más rápido.
"""

MENU = {
    "espresso":  {"nombre": "Espresso",       "precio": 35, "segundos": 3},
    "americano": {"nombre": "Americano",      "precio": 40, "segundos": 4},
    "latte":     {"nombre": "Latte",          "precio": 55, "segundos": 6},
    "capuchino": {"nombre": "Capuchino",      "precio": 55, "segundos": 6},
    "chai":      {"nombre": "Chai latte",     "precio": 50, "segundos": 5},
    "frappe":    {"nombre": "Frappé de café", "precio": 65, "segundos": 9},
}

SUCURSALES = ["centro", "norte", "sur"]


def total(bebidas: list[dict]) -> int:
    return sum(MENU[b["bebida"]]["precio"] * b["cantidad"] for b in bebidas)


def tiempo_preparacion(bebidas: list[dict], escala: float) -> float:
    return sum(MENU[b["bebida"]]["segundos"] * b["cantidad"] for b in bebidas) * escala
