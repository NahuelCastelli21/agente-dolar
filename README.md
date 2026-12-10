# 💵 Agente del dólar

![CI/CD](https://github.com/NahuelCastelli21/agente-dolar/actions/workflows/ci-cd.yml/badge.svg)

https://github.com/user-attachments/assets/6a4fa26b-20a0-4fb2-9b82-4acac1d0a5a1

Un agente con **Claude** que responde en lenguaje natural preguntas sobre el dólar en Argentina (*"¿cuál fue el máximo del blue este año?"*, *"¿cuánto varió el MEP en el último mes?"*, *"¿cuál es la brecha?"*) y devuelve **la respuesta, un gráfico y el SQL que usó**.

Por dentro es un agente **text-to-SQL con tool use**: Claude escribe las consultas, el código las ejecuta con guardrails de solo lectura y Claude redacta la respuesta solo con esos resultados. Los datos se descargan con un ETL desde la API pública de [ArgentinaDatos](https://argentinadatos.com/).

## Cómo funciona

```mermaid
flowchart LR
    U[Usuario] --> UI[Chat en Streamlit]
    UI -->|POST /preguntar| API[FastAPI]
    API --> A[Agente: Claude + tool use]
    A -->|consultar_sql| DB[(SQLite: cotizaciones)]
    A -->|crear_grafico| DB
    A --> API
    API -->|respuesta + gráfico + SQL| UI
    ETL[ETL: API ArgentinaDatos] --> DB
```

1. **ETL:** descarga las cotizaciones (oficial, blue, MEP, CCL, mayorista, cripto, tarjeta) y las carga en SQLite. Si no hay internet, usa datos **sintéticos** de ejemplo y la app lo avisa.
2. **El agente recibe la pregunta** junto con el esquema de la base y el rango de fechas disponible para cada casa.
3. **Claude pide herramientas:** `consultar_sql` para obtener los números y `crear_grafico` cuando hace falta mostrar una evolución.
4. **El código ejecuta cada herramienta** y le devuelve el resultado. Si el SQL tiene un error, Claude lo ve y lo corrige.
5. **Claude responde** con el dato, la fecha y la casa. La interfaz muestra el gráfico y, en un desplegable, el SQL que se ejecutó.

## Guardrails

El modelo pide, pero quien ejecuta es el código. Hay tres capas, una debajo de la otra:

| Capa | Control |
| --- | --- |
| Validación del SQL | Una sola consulta, solo `SELECT` o `WITH`, sin palabras de escritura ni de sistema |
| Conexión | La base se abre en **modo solo lectura**: aunque algo pasara el filtro, no puede escribir |
| Volumen | Tope de filas por consulta y de llamadas a herramientas por pregunta |

Los gráficos siguen la misma idea: Claude puede pedir que se destaque el máximo, el mínimo, el último valor o el promedio, pero **la posición y el valor de cada marca los calcula el código** sobre los datos del gráfico, y las anotaciones en fechas que no existen se descartan.

Además, el prompt obliga a que **todo número salga de una consulta**, y el agente responde "no tengo datos" ante otras monedas o fechas fuera de rango.

## Evaluación: execution accuracy

Con datos que cambian todos los días, no sirve guardar "la respuesta correcta". Por eso cada pregunta del golden set (`eval/golden_set.csv`) trae un **SQL de referencia**: se ejecuta sobre la misma base y la respuesta del agente acierta si contiene ese número, con tolerancia.

```bash
python -m agente_dolar.evaluate run --min-accuracy 0.9      # gate de calidad
python -m agente_dolar.evaluate compare v1.csv v2.csv       # McNemar entre dos versiones
```

El reporte incluye el intervalo de confianza de Wilson y el consumo de tokens.

## CI/CD

```mermaid
flowchart LR
    P[push / PR] --> T[test: ruff + pytest]
    T --> E[evaluate: >= 90% de aciertos]
    E --> D[docker: build + smoke test con datos reales]
    D -->|solo main| PUB[publish: imágenes a GHCR]
```

- **test:** lint y tests, incluido el loop de tool use con un cliente de Claude simulado (sin gastar tokens).
- **evaluate:** el gate de calidad sobre datos fijos, así el resultado no depende del día.
- **docker:** construye las imágenes, levanta la API (que descarga datos reales) y hace una pregunta de punta a punta.
- **publish:** en `main`, publica las imágenes `api` y `ui` en GitHub Container Registry.
- **eval-claude.yml:** la misma evaluación con Claude real; se corre a mano y la clave sale de los secretos del repo.

## Cómo correrlo

**Con Docker:**

```bash
docker compose up --build
```

- Chat: http://localhost:8501
- API: http://localhost:8000/docs

Sin `.env` responde el **agente local** (reglas fijas, sin claves). Para que responda Claude, copiá `.env.example` como `.env`, completá `ANTHROPIC_API_KEY` y volvé a correr `docker compose up --build`.

**Sin Docker:**

```bash
pip install -e ".[dev,api,ui,claude]"
python -m agente_dolar.etl
uvicorn agente_dolar.api:app --reload                     # terminal 1
API_URL=http://localhost:8000 streamlit run ui/app.py     # terminal 2
```

## Estructura

```
src/agente_dolar/
  etl.py        API de ArgentinaDatos → SQLite (o datos de ejemplo)
  tools.py      SQL de solo lectura, gráficos y formato
  agent.py      ClaudeAgent (tool use) y LocalAgent (reglas)
  evaluate.py   execution accuracy, Wilson y McNemar
  api.py        FastAPI con trazabilidad
ui/app.py       chat con gráficos (Plotly) y SQL visible
eval/           golden set con SQL de referencia
tests/          pytest
```

> Los datos de ejemplo son sintéticos y solo sirven para probar el sistema. Los datos reales provienen de la API pública de ArgentinaDatos.
