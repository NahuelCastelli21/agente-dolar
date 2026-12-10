"""ETL: cotizaciones del dólar → SQLite.

    python -m agente_dolar.etl              # API si hay internet, si no datos de ejemplo
    python -m agente_dolar.etl --fuente api
    python -m agente_dolar.etl --fuente ejemplo

Fuente real: API pública de ArgentinaDatos (sin autenticación).
Los datos de ejemplo son SINTÉTICOS: sirven para tests, CI y demos sin internet.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import urllib.request
from datetime import date, timedelta
from pathlib import Path

import numpy as np

from .config import API_URL, Config

SCHEMA = """
CREATE TABLE IF NOT EXISTS cotizaciones (
    fecha  TEXT NOT NULL,   -- YYYY-MM-DD
    casa   TEXT NOT NULL,   -- oficial, blue, bolsa, contadoconliqui, mayorista, cripto, tarjeta
    compra REAL,
    venta  REAL NOT NULL,
    PRIMARY KEY (fecha, casa)
);
CREATE INDEX IF NOT EXISTS idx_casa_fecha ON cotizaciones (casa, fecha);
CREATE TABLE IF NOT EXISTS meta (clave TEXT PRIMARY KEY, valor TEXT);
"""


def extract_api(url: str = API_URL, timeout: int = 30) -> list[dict]:
    request = urllib.request.Request(url, headers={"User-Agent": "agente-dolar/0.1"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def transform(raw: list[dict]) -> list[tuple]:
    """Normaliza fechas y descarta filas incompletas."""
    rows = []
    for item in raw:
        fecha = str(item.get("fecha", ""))[:10].replace("/", "-")
        casa = str(item.get("casa", "")).lower()
        venta = item.get("venta")
        if len(fecha) == 10 and casa and venta is not None:
            rows.append((fecha, casa, item.get("compra"), float(venta)))
    return rows


def sample_data(start: date = date(2025, 1, 2), end: date = date(2026, 12, 4), seed: int = 42) -> list[tuple]:
    """Serie SINTÉTICA de días hábiles: un paseo aleatorio con tendencia, reproducible."""
    rng = np.random.default_rng(seed)
    days = [start + timedelta(d) for d in range((end - start).days + 1)]
    days = [d for d in days if d.weekday() < 5]
    # Un factor común (el oficial) y, para cada casa, una prima que oscila alrededor de un valor típico.
    oficial = 1060.0 * np.exp(np.cumsum(rng.normal(0.0006, 0.004, len(days))))
    premiums = {"oficial": 1.0, "mayorista": 0.97, "bolsa": 1.10, "contadoconliqui": 1.12, "blue": 1.15}
    rows = []
    for casa, target in premiums.items():
        premium = np.full(len(days), target)
        if casa != "oficial":
            for i in range(1, len(days)):  # proceso que vuelve a la media (AR(1))
                premium[i] = target + 0.95 * (premium[i - 1] - target) + rng.normal(0, 0.006)
        for d, venta in zip(days, oficial * premium, strict=True):
            rows.append((d.isoformat(), casa, round(float(venta) * 0.965, 2), round(float(venta), 2)))
    return rows


def load(rows: list[tuple], db_path: str, fuente: str) -> int:
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        conn.executescript(SCHEMA)
        conn.executemany(
            "INSERT OR REPLACE INTO cotizaciones (fecha, casa, compra, venta) VALUES (?, ?, ?, ?)", rows
        )
        conn.execute("INSERT OR REPLACE INTO meta VALUES ('fuente', ?)", (fuente,))
        conn.execute("INSERT OR REPLACE INTO meta VALUES ('actualizado', ?)", (date.today().isoformat(),))
    return len(rows)


def run(fuente: str, db_path: str) -> str:
    if fuente in {"api", "auto"}:
        try:
            rows = transform(extract_api())
            n = load(rows, db_path, "ArgentinaDatos")
            print(f"Cargadas {n} cotizaciones reales de ArgentinaDatos.")
            return "ArgentinaDatos"
        except Exception as error:  # sin internet, API caída, red que bloquea, etc.
            if fuente == "api":
                raise
            print(f"No se pudo usar la API ({error}). Uso datos de ejemplo.")
    n = load(sample_data(), db_path, "ejemplo sintético")
    print(f"Cargadas {n} cotizaciones SINTÉTICAS de ejemplo.")
    return "ejemplo sintético"


def main() -> None:
    parser = argparse.ArgumentParser(prog="agente_dolar.etl")
    parser.add_argument("--fuente", choices=["auto", "api", "ejemplo"], default=None)
    args = parser.parse_args()
    cfg = Config()
    run(args.fuente or cfg.data_source, cfg.db_path)


if __name__ == "__main__":
    main()
