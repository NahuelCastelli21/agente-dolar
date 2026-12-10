"""API HTTP del agente.

Local:      uvicorn agente_dolar.api:app --reload
En Docker:  la levanta el contenedor `api`.
"""
from __future__ import annotations

import json
import logging
import time
import uuid
from functools import lru_cache

from fastapi import FastAPI, Request
from pydantic import BaseModel, Field

from .agent import get_agent

logging.basicConfig(level=logging.INFO, format="%(message)s")
log = logging.getLogger("agente_dolar")

app = FastAPI(title="Agente del dólar", version="0.1.0")


@lru_cache(maxsize=1)
def agent():
    return get_agent()


class Question(BaseModel):
    pregunta: str = Field(min_length=3, max_length=500)


@app.middleware("http")
async def trazabilidad(request: Request, call_next):
    request_id = request.headers.get("x-request-id", uuid.uuid4().hex[:12])
    start = time.perf_counter()
    response = await call_next(request)
    ms = round((time.perf_counter() - start) * 1000, 1)
    response.headers["x-request-id"] = request_id
    response.headers["x-latency-ms"] = str(ms)
    log.info(json.dumps({"request_id": request_id, "path": request.url.path,
                         "status": response.status_code, "latency_ms": ms}))
    return response


@app.get("/salud")
def salud() -> dict:
    return {"estado": "ok", "version": app.version}


@app.get("/fuente")
def fuente() -> dict:
    """Qué datos está usando: reales (ArgentinaDatos) o de ejemplo, y el esquema disponible."""
    db = agent().db
    return {"fuente": db.fuente(), "esquema": db.schema_text()}


@app.get("/resumen")
def resumen() -> list[dict]:
    """Última cotización de las casas principales y su variación diaria. SQL directo, sin LLM."""
    db = agent().db
    tarjetas = []
    for casa, nombre in (("oficial", "Oficial"), ("blue", "Blue"), ("bolsa", "MEP"), ("contadoconliqui", "CCL")):
        filas = db.query(f"SELECT fecha, venta FROM cotizaciones WHERE casa = '{casa}' ORDER BY fecha DESC LIMIT 2")
        if not filas["filas"]:
            continue
        (fecha, venta), anterior = filas["filas"][0], filas["filas"][1:]
        variacion = (venta / anterior[0][1] - 1) * 100 if anterior else None
        tarjetas.append({"casa": casa, "nombre": nombre, "fecha": fecha, "venta": venta, "variacion": variacion})
    return tarjetas


@app.post("/preguntar")
def preguntar(body: Question) -> dict:
    result = agent().answer(body.pregunta)
    log.info(json.dumps({"evento": "respuesta", "estado": result["estado"], "herramientas": result["herramientas"],
                         "tokens": result["tokens"]}))
    return result
