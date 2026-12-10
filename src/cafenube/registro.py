"""Logs: una línea JSON por evento (se ven con `make logs`)."""

import json
import sys
from datetime import datetime, timezone


def log(quien: str, evento: str, **datos) -> None:
    linea = {"hora": datetime.now(timezone.utc).strftime("%H:%M:%S.%f")[:-3],
             "quien": quien, "evento": evento, **datos}
    print(json.dumps(linea, ensure_ascii=False), file=sys.stdout, flush=True)
