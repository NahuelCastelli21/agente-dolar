"""Configuración leída de variables de entorno (.env)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field

try:
    from dotenv import load_dotenv

    load_dotenv(override=True)  # el .env manda sobre variables viejas de la terminal
except ImportError:
    pass


def _env(name: str, default: str) -> str:
    return os.getenv(name, default)


@dataclass
class Config:
    # "local": agente por reglas, sin claves (tests, CI y demo offline).
    # "claude": Claude con tool use escribe y ejecuta el SQL.
    agent_backend: str = field(default_factory=lambda: _env("AGENT_BACKEND", "local"))
    claude_model: str = field(default_factory=lambda: _env("CLAUDE_MODEL", "claude-sonnet-5-5"))
    db_path: str = field(default_factory=lambda: _env("DB_PATH", "data/cotizaciones.db"))
    # "api": descarga de ArgentinaDatos. "ejemplo": datos sintéticos. "auto": intenta la API y si falla usa el ejemplo.
    data_source: str = field(default_factory=lambda: _env("DATA_SOURCE", "auto"))
    max_tool_calls: int = field(default_factory=lambda: int(_env("MAX_TOOL_CALLS", "6")))
    max_rows: int = field(default_factory=lambda: int(_env("MAX_ROWS", "2000")))


API_URL = "https://api.argentinadatos.com/v1/cotizaciones/dolares"

CASAS = {
    "oficial": "Dólar oficial (Banco Nación)",
    "blue": "Dólar blue (informal)",
    "bolsa": "Dólar MEP o bolsa",
    "contadoconliqui": "Contado con liquidación (CCL)",
    "mayorista": "Dólar mayorista",
    "cripto": "Dólar cripto",
    "tarjeta": "Dólar tarjeta",
}
