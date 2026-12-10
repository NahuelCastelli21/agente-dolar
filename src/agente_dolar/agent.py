"""Agentes que responden preguntas sobre el dólar.

- ClaudeAgent: Claude con tool use. Decide qué SQL correr y si hace falta un gráfico.
- LocalAgent: reglas fijas, sin claves. Sirve para tests, CI y demo offline.

Los dos devuelven lo mismo: {respuesta, sql, graficos, estado, herramientas, tokens}.
"""
from __future__ import annotations

import json
import re
import unicodedata
from datetime import date, timedelta

from .config import CASAS, Config
from .tools import Database, SQLRejected, build_chart, fmt_ars, fmt_pct

TOOLS = [
    {
        "name": "consultar_sql",
        "description": "Ejecuta una consulta SELECT de SQLite sobre la tabla cotizaciones y devuelve columnas y filas. "
        "Usala para obtener cualquier número antes de mencionarlo.",
        "input_schema": {
            "type": "object",
            "properties": {"sql": {"type": "string", "description": "Una sola consulta SELECT."}},
            "required": ["sql"],
        },
    },
    {
        "name": "crear_grafico",
        "description": "Crea un gráfico para mostrarle al usuario. El SQL debe devolver la fecha (o categoría) en la "
        "primera columna y una o más columnas numéricas, o el formato (fecha, casa, valor). Ordená por fecha. "
        "Si el usuario pide varios gráficos, llamala una vez por cada uno.",
        "input_schema": {
            "type": "object",
            "properties": {
                "sql": {"type": "string"},
                "titulo": {"type": "string"},
                "tipo": {"type": "string", "enum": ["line", "bar"]},
                "destacar": {
                    "type": "array",
                    "items": {"type": "string", "enum": ["maximo", "minimo", "ultimo", "promedio"]},
                    "description": "Puntos que el código marca en el gráfico, calculados sobre los datos.",
                },
                "anotaciones": {
                    "type": "array",
                    "description": "Textos cortos en fechas puntuales que existan en los datos.",
                    "items": {
                        "type": "object",
                        "properties": {"fecha": {"type": "string"}, "texto": {"type": "string"},
                                       "serie": {"type": "string"}},
                        "required": ["fecha", "texto"],
                    },
                },
            },
            "required": ["sql", "titulo"],
        },
    },
]

SYSTEM = """Sos un analista de datos que responde preguntas sobre la cotización del dólar en Argentina.
Hoy es {hoy}.

{esquema}

Reglas:
- Todo número que menciones tiene que salir de consultar_sql. Nunca inventes ni estimes valores.
- Si piden evolución, tendencia, comparación en el tiempo o un gráfico, usá crear_grafico.
- Si piden señalar el máximo, el mínimo, el último valor o el promedio, usá el parámetro destacar de crear_grafico.
  Nunca escribas vos esos valores en las anotaciones: el código los calcula.
- Si no hay datos para lo que piden (otra moneda, fechas fuera de rango), decilo claramente.
- Si no dicen qué dólar, usá el blue y aclaralo.
- Respondé en español, en 1 a 3 oraciones: el dato, la fecha y la casa. Números en formato argentino ($1.234,56).
"""


def _empty(estado: str = "ok") -> dict:
    return {"respuesta": "", "sql": [], "graficos": [], "estado": estado, "herramientas": [], "tokens": 0}


class ClaudeAgent:
    def __init__(self, cfg: Config, db: Database):
        import anthropic  # pip install anthropic; usa ANTHROPIC_API_KEY

        self.client = anthropic.Anthropic()
        self.cfg, self.db = cfg, db

    def _run_tool(self, name: str, args: dict, out: dict) -> str:
        out["herramientas"].append(name)
        out["sql"].append(args.get("sql", ""))
        result = self.db.query(args["sql"])
        if name == "crear_grafico":
            out["graficos"].append(build_chart(result, args.get("titulo", ""), args.get("tipo", "line"),
                                               args.get("destacar"), args.get("anotaciones")))
            return f"Gráfico creado con {len(result['filas'])} puntos."
        preview = {**result, "filas": result["filas"][:50]}  # al modelo le alcanza con una muestra
        return json.dumps(preview, ensure_ascii=False, default=str)

    def answer(self, question: str) -> dict:
        out = _empty()
        system = SYSTEM.format(hoy=date.today().isoformat(), esquema=self.db.schema_text())
        messages = [{"role": "user", "content": question}]
        for _ in range(self.cfg.max_tool_calls):
            response = self.client.messages.create(
                model=self.cfg.claude_model, max_tokens=1500, system=system, tools=TOOLS, messages=messages
            )
            out["tokens"] += response.usage.input_tokens + response.usage.output_tokens
            if response.stop_reason != "tool_use":
                out["respuesta"] = "".join(b.text for b in response.content if b.type == "text").strip()
                return out
            messages.append({"role": "assistant", "content": response.content})
            results = []
            for block in response.content:
                if block.type != "tool_use":
                    continue
                try:
                    content, is_error = self._run_tool(block.name, block.input, out), False
                except (SQLRejected, ValueError) as error:
                    content, is_error = f"Error: {error}", True
                except Exception as error:  # error de SQL: el modelo puede corregirlo y reintentar
                    content, is_error = f"Error al ejecutar: {error}", True
                results.append(
                    {"type": "tool_result", "tool_use_id": block.id, "content": content, "is_error": is_error}
                )
            messages.append({"role": "user", "content": results})
        out.update(estado="limite", respuesta="No pude completar la consulta en los pasos permitidos.")
        return out


def _normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    return "".join(ch for ch in text if not unicodedata.combining(ch))


def _fecha(iso: str) -> str:
    y, m, d = iso.split("-")
    return f"{d}/{m}/{y}"


class LocalAgent:
    """Agente por reglas: detecta la intención y la casa, y arma SQL a partir de plantillas."""

    KEYWORDS = {
        "blue": "blue", "oficial": "oficial", "mep": "bolsa", "bolsa": "bolsa", "ccl": "contadoconliqui",
        "contado": "contadoconliqui", "mayorista": "mayorista", "cripto": "cripto", "tarjeta": "tarjeta",
    }

    def __init__(self, cfg: Config, db: Database):
        self.cfg, self.db = cfg, db

    def _q(self, sql: str, out: dict) -> list:
        out["sql"].append(sql)
        out["herramientas"].append("consultar_sql")
        return self.db.query(sql)["filas"]

    def _chart(self, sql: str, titulo: str, out: dict, destacar: list[str] | None = None) -> None:
        out["sql"].append(sql)
        out["herramientas"].append("crear_grafico")
        out["graficos"].append(build_chart(self.db.query(sql), titulo, destacar=destacar))

    def answer(self, question: str) -> dict:
        out = _empty()
        q = _normalize(question)
        otra = re.search(r"\b(euro|real|reales|libra|yuan|peso chileno|bitcoin)\b", q)
        if otra:
            texto = f"Solo tengo cotizaciones del dólar; no tengo datos de {otra.group(1)}."
            out.update(estado="sin_datos", respuesta=texto)
            return out
        casa = next((c for k, c in self.KEYWORDS.items() if re.search(rf"\b{k}\b", q)), "blue")
        nombre = CASAS.get(casa, casa)
        rango = self._q(f"SELECT MIN(fecha), MAX(fecha) FROM cotizaciones WHERE casa = '{casa}'", out)[0]
        if rango[0] is None:
            out.update(estado="sin_datos", respuesta=f"No tengo cotizaciones del {nombre}.")
            return out
        primera, ultima = rango
        year_match = re.search(r"\b(20\d\d)\b", q)
        year = year_match.group(1) if year_match else ultima[:4]
        if not (primera[:4] <= year <= ultima[:4]):
            out.update(estado="sin_datos", respuesta=f"No tengo datos de {year}: hay desde {_fecha(primera)} "
                       f"hasta {_fecha(ultima)}.")
            return out
        serie_anio = (f"SELECT fecha, venta AS {casa} FROM cotizaciones "
                      f"WHERE casa = '{casa}' AND strftime('%Y', fecha) = '{year}' ORDER BY fecha")

        if "brecha" in q:
            sql = ("SELECT b.fecha, ROUND((b.venta / o.venta - 1) * 100, 1) AS brecha FROM cotizaciones b "
                   "JOIN cotizaciones o ON o.fecha = b.fecha AND o.casa = 'oficial' "
                   f"WHERE b.casa = 'blue' AND strftime('%Y', b.fecha) = '{year}' ORDER BY b.fecha")
            filas = self._q(sql, out)
            fecha, brecha = filas[-1]
            out["respuesta"] = f"La brecha entre el blue y el oficial es de {fmt_pct(brecha)} al {_fecha(fecha)}."
            serie = {"columnas": ["fecha", "brecha"], "filas": filas}
            out["graficos"].append(build_chart(serie, f"Brecha blue/oficial {year} (%)"))
            out["herramientas"].append("crear_grafico")
            return out

        for palabras, funcion, texto in ((("maximo", "mas alto", "pico"), "MAX", "máximo"),
                                         (("minimo", "mas bajo", "piso"), "MIN", "mínimo")):
            if any(p in q for p in palabras):
                valor, fecha = self._q(
                    f"SELECT venta, fecha FROM cotizaciones WHERE casa = '{casa}' AND strftime('%Y', fecha) = '{year}' "
                    f"ORDER BY venta {'DESC' if funcion == 'MAX' else 'ASC'}, fecha LIMIT 1", out)[0]
                out["respuesta"] = f"El {texto} del {nombre} en {year} fue {fmt_ars(valor)}, el {_fecha(fecha)}."
                marca = "maximo" if funcion == "MAX" else "minimo"
                self._chart(serie_anio, f"{nombre} en {year}", out, destacar=[marca])
                return out

        if "promedio" in q:
            valor = self._q(f"SELECT AVG(venta) FROM cotizaciones WHERE casa = '{casa}' "
                            f"AND strftime('%Y', fecha) = '{year}'", out)[0][0]
            out["respuesta"] = f"El promedio del {nombre} en {year} fue {fmt_ars(valor)}."
            self._chart(serie_anio, f"{nombre} en {year}", out, destacar=["promedio"])
            return out

        if any(p in q for p in ("variacion", "vario", "varia", "subio", "bajo", "cambio", "aumento")):
            dias, periodo = (7, "la última semana") if "semana" in q else (30, "el último mes")
            if re.search(r"\bano\b", q) or year_match:
                desde, periodo = f"{year}-01-01", f"lo que va de {year}" if year == ultima[:4] else f"{year}"
            else:
                desde = (date.fromisoformat(ultima) - timedelta(days=dias)).isoformat()
            hasta = ultima if year == ultima[:4] else f"{year}-12-31"
            filas = self._q(f"SELECT fecha, venta FROM cotizaciones WHERE casa = '{casa}' "
                            f"AND fecha >= '{desde}' AND fecha <= '{hasta}' ORDER BY fecha", out)
            (f0, v0), (f1, v1) = filas[0], filas[-1]
            out["respuesta"] = (f"El {nombre} pasó de {fmt_ars(v0)} ({_fecha(f0)}) a {fmt_ars(v1)} ({_fecha(f1)}): "
                                f"una variación de {fmt_pct((v1 / v0 - 1) * 100)} en {periodo}.")
            self._chart(f"SELECT fecha, venta AS {casa} FROM cotizaciones WHERE casa = '{casa}' "
                        f"AND fecha >= '{desde}' AND fecha <= '{hasta}' ORDER BY fecha", f"{nombre}: {periodo}", out)
            return out

        if any(p in q for p in ("evolucion", "grafico", "historico", "tendencia", "compar")):
            self._chart(f"SELECT fecha, casa, venta FROM cotizaciones WHERE strftime('%Y', fecha) = '{year}' "
                        "AND casa IN ('oficial', 'blue', 'bolsa', 'contadoconliqui') ORDER BY fecha",
                        f"Cotizaciones en {year}", out)
            out["respuesta"] = f"Te muestro la evolución de las principales cotizaciones en {year}."
            return out

        fecha, compra, venta = self._q(f"SELECT fecha, compra, venta FROM cotizaciones WHERE casa = '{casa}' "
                                       "ORDER BY fecha DESC LIMIT 1", out)[0]
        compra_txt = f"compra {fmt_ars(compra)}, " if compra is not None else ""
        out["respuesta"] = f"El {nombre} cotiza a {compra_txt}venta {fmt_ars(venta)} (último dato: {_fecha(fecha)})."
        return out


def get_agent(cfg: Config | None = None):
    cfg = cfg or Config()
    db = Database(cfg.db_path, cfg.max_rows)
    return ClaudeAgent(cfg, db) if cfg.agent_backend == "claude" else LocalAgent(cfg, db)
