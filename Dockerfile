# syntax=docker/dockerfile:1
# Dos imágenes desde una receta:  --target api  y  --target ui
FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
RUN useradd --create-home --uid 1000 appuser

# ---------- API: agente + ETL ----------
FROM base AS api
COPY pyproject.toml ./
COPY src ./src
RUN pip install ".[claude,api]"
COPY eval ./eval
RUN mkdir -p data && chown -R appuser /app
USER appuser
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/salud')"
# Al arrancar: corre el ETL (datos reales si hay internet, si no de ejemplo) y levanta la API.
CMD ["sh", "-c", "python -m agente_dolar.etl && uvicorn agente_dolar.api:app --host 0.0.0.0 --port 8000"]

# ---------- UI: chat en Streamlit ----------
FROM base AS ui
RUN pip install "streamlit>=1.40" "requests>=2.32" "pandas>=2.2" "plotly>=5.24"
COPY ui ./ui
COPY .streamlit ./.streamlit
USER appuser
EXPOSE 8501
CMD ["streamlit", "run", "ui/app.py", "--server.port=8501", "--server.address=0.0.0.0"]
