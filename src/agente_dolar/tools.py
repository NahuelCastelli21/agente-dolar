"""Herramientas del agente: SQL de solo lectura y gráficos.

Acá viven los guardrails: el modelo pide una herramienta, pero quien la ejecuta
(y decide si se puede ejecutar) es este código.
"""
from __future__ import annotations

import re
import sqlite3
from pathlib import Path

from .config import CASAS

FORBIDDEN = re.compile(
    r"\b(insert|update|delete|drop|alter|create|attach|detach|pragma|replace|vacuum|reindex)\b", re.IGNORECASE
)


class SQLRejected(ValueError):
    """La consulta no pasó los controles y no se ejecutó."""


def validate_sql(sql: str) -> str:
    """Guardrail 1: solo una consulta, solo lectura (SELECT o WITH)."""
    cleaned = sql.strip().rstrip(";").strip()
    if ";" in cleaned:
        raise SQLRejected("Solo se permite una consulta por vez.")
    if not re.match(r"^(select|with)\b", cleaned, re.IGNORECASE):
        raise SQLRejected("Solo se permiten consultas SELECT.")
    if FORBIDDEN.search(cleaned):
        raise SQLRejected("La consulta contiene operaciones de escritura o de sistema.")
    return cleaned


class Database:
    def __init__(self, path: str, max_rows: int = 2000):
        if not Path(path).exists():
            raise FileNotFoundError(f"No existe {path}. Corré primero: python -m agente_dolar.etl")
        self.path = path
        self.max_rows = max_rows

    def _connect(self) -> sqlite3.Connection:
        # Guardrail 2: la conexión se abre en modo solo lectura, aunque el SQL pasara los filtros.
        return sqlite3.connect(Path(self.path).resolve().as_uri() + "?mode=ro", uri=True)

    def query(self, sql: str) -> dict:
        sql = validate_sql(sql)
        with self._connect() as conn:
            cursor = conn.execute(sql)
            columns = [c[0] for c in cursor.description]
            rows = cursor.fetchmany(self.max_rows + 1)  # Guardrail 3: tope de filas
        truncated = len(rows) > self.max_rows
        return {"columnas": columns, "filas": [list(r) for r in rows[: self.max_rows]], "truncado": truncated}

    def fuente(self) -> str:
        try:
            return self.query("SELECT valor FROM meta WHERE clave = 'fuente'")["filas"][0][0]
        except (IndexError, sqlite3.Error):
            return "desconocida"

    def schema_text(self) -> str:
        """Descripción de la base para el prompt: tablas, casas y rango de fechas de cada una."""
        ranges = self.query(
            "SELECT casa, MIN(fecha), MAX(fecha), COUNT(*) FROM cotizaciones GROUP BY casa ORDER BY casa"
        )["filas"]
        lines = [
            "Tabla cotizaciones(fecha TEXT 'YYYY-MM-DD', casa TEXT, compra REAL, venta REAL).",
            "Una fila por casa y día hábil. Usá 'venta' como precio salvo que pidan compra.",
            "Casas disponibles:",
        ]
        for casa, desde, hasta, n in ranges:
            lines.append(f"- '{casa}' ({CASAS.get(casa, casa)}): {n} días, de {desde} a {hasta}")
        lines.append(f"Fuente de los datos: {self.fuente()}.")
        return "\n".join(lines)


DESTACABLES = ("maximo", "minimo", "ultimo", "promedio")


def _fmt_valor(value: float, serie: str) -> str:
    es_porcentaje = any(p in serie.lower() for p in ("pct", "porcentaje", "brecha", "variacion", "%"))
    return fmt_pct(value) if es_porcentaje else fmt_ars(value)


def _fmt_fecha(x) -> str:
    text = str(x)
    return f"{text[8:10]}/{text[5:7]}/{text[:4]}" if len(text) >= 10 and text[4] == "-" else text


def build_chart(result: dict, titulo: str, tipo: str = "line",
                destacar: list[str] | None = None, anotaciones: list[dict] | None = None) -> dict:
    """Convierte el resultado de una consulta en un gráfico.

    Acepta formato ancho (fecha, serie1, serie2...) o largo (fecha, casa, valor).
    `destacar` marca puntos calculados por el código (máximo, mínimo, último, promedio)
    y `anotaciones` agrega textos en fechas puntuales: el modelo elige QUÉ marcar,
    pero los valores siempre salen de los datos, nunca del modelo.
    """
    columns, rows = result["columnas"], result["filas"]
    if len(columns) < 2 or not rows:
        raise ValueError("El gráfico necesita al menos dos columnas y una fila.")
    long_format = len(columns) == 3 and isinstance(rows[0][1], str)
    if long_format:
        x = sorted({r[0] for r in rows})
        series: dict[str, list] = {}
        index = {value: i for i, value in enumerate(x)}
        for fecha, name, value in rows:
            series.setdefault(name, [None] * len(x))[index[fecha]] = value
    else:
        x = [r[0] for r in rows]
        series = {col: [r[i] for r in rows] for i, col in enumerate(columns) if i > 0}

    marcas, lineas = [], []
    for nombre, valores in series.items():
        puntos = [(xi, v) for xi, v in zip(x, valores, strict=True) if v is not None]
        if not puntos:
            continue
        for tipo_marca in destacar or []:
            if tipo_marca in ("maximo", "minimo"):
                elegir, etiqueta = (max, "Máx") if tipo_marca == "maximo" else (min, "Mín")
                xi, v = elegir(puntos, key=lambda p: p[1])
                texto = f"{etiqueta} {_fmt_valor(v, nombre)} ({_fmt_fecha(xi)})"
                marcas.append({"x": xi, "y": v, "serie": nombre, "texto": texto})
            elif tipo_marca == "ultimo":
                xi, v = puntos[-1]
                marcas.append({"x": xi, "y": v, "serie": nombre, "texto": f"Último {_fmt_valor(v, nombre)}"})
            elif tipo_marca == "promedio":
                promedio = sum(v for _, v in puntos) / len(puntos)
                lineas.append({"y": promedio, "serie": nombre, "texto": f"Promedio {_fmt_valor(promedio, nombre)}"})
        for nota in anotaciones or []:
            fecha = str(nota.get("fecha", ""))
            if nota.get("serie", nombre) != nombre:
                continue
            match = next(((xi, v) for xi, v in puntos if str(xi) == fecha), None)
            if match:  # solo si la fecha existe en los datos: no se dibujan puntos inventados
                marcas.append({"x": match[0], "y": match[1], "serie": nombre, "texto": str(nota.get("texto", ""))[:60]})

    return {"titulo": titulo, "tipo": "bar" if tipo == "bar" else "line", "x": x, "series": series,
            "marcas": marcas, "lineas": lineas}


def fmt_ars(value: float) -> str:
    """1234.5 → '$1.234,50' (formato argentino)."""
    text = f"{value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"${text}"


def fmt_pct(value: float) -> str:
    return f"{value:+.1f}%".replace(".", ",")
