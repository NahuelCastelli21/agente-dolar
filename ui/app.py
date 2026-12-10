"""Chat del agente del dólar, con gráficos y el SQL a la vista.

Local:      API_URL=http://localhost:8000 streamlit run ui/app.py
En Docker:  la levanta el contenedor `ui`.
"""
import os

import pandas as pd
import plotly.express as px
import requests
import streamlit as st

API_URL = os.getenv("API_URL", "http://localhost:8000")
NOMBRE = os.getenv("NOMBRE_USUARIO", "")
GITHUB = os.getenv("GITHUB_URL", "https://github.com/NahuelCastelli21/agente-dolar")
SUGERENCIAS = [
    "¿A cuánto está el dólar blue?",
    "¿Cuál fue el máximo del blue este año?",
    "¿Cuál es la brecha entre el blue y el oficial?",
    "Compará el oficial, el MEP y el blue en 2026",
]

st.set_page_config(page_title="Asistente del dólar", page_icon="💵", layout="wide")
st.markdown(
    """
    <style>
      .block-container {max-width: 1100px; padding-top: 2rem;}
      .saludo {font-size: 2.2rem; font-weight: 700; margin-bottom: 0;}
      .subtitulo {color: #B4B2A9; font-size: 1.05rem; margin-top: 0.2rem;}
      [data-testid="stMetric"] {background: #1A1D24; border: 1px solid #2C2F36; border-radius: 14px;
                                padding: 14px 18px;}
      [data-testid="stChatMessage"] {border-radius: 14px;}
      div.stButton > button {border-radius: 999px; border: 1px solid #2C2F36; font-size: 0.9rem;}
      footer {visibility: hidden;}
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_data(ttl=300)
def get_json(path: str):
    try:
        return requests.get(f"{API_URL}{path}", timeout=10).json()
    except requests.RequestException:
        return None


def fmt_ars(value: float) -> str:
    return "$" + f"{value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


# ---------- barra lateral ----------
with st.sidebar:
    st.markdown("## 💵 Asistente del dólar")
    st.markdown("Agente con **Claude** que responde en lenguaje natural, escribe el SQL y arma los gráficos.")
    fuente = (get_json("/fuente") or {}).get("fuente", "sin conexión")
    st.markdown(f"**Datos:** {fuente}")
    st.markdown("**Stack:** Claude · tool use · SQLite · FastAPI · Streamlit · Docker · CI/CD")
    st.link_button("Ver el código en GitHub", GITHUB, use_container_width=True)
    if st.button("Nueva conversación", use_container_width=True):
        st.session_state.historial = []
        st.rerun()

# ---------- encabezado ----------
saludo = f"Hola, {NOMBRE} 👋" if NOMBRE else "Hola 👋"
st.markdown(f'<p class="saludo">{saludo}</p>', unsafe_allow_html=True)
st.markdown('<p class="subtitulo">Preguntame lo que quieras sobre el dólar: precios, máximos, brechas, '
            "variaciones y gráficos.</p>", unsafe_allow_html=True)
if "ejemplo" in fuente:
    st.warning("Estás viendo **datos de ejemplo sintéticos**, no cotizaciones reales.", icon="⚠️")

tarjetas = get_json("/resumen") or []
if tarjetas:
    columnas = st.columns(len(tarjetas))
    for col, t in zip(columnas, tarjetas, strict=True):
        delta = f"{t['variacion']:+.2f}%".replace(".", ",") if t["variacion"] is not None else None
        col.metric(f"Dólar {t['nombre']}", fmt_ars(t["venta"]), delta, delta_color="inverse")
    fecha = tarjetas[0]["fecha"]
    st.caption(f"Último dato: {fecha[8:10]}/{fecha[5:7]}/{fecha[:4]} · variación contra el día anterior")


# ---------- chat ----------
def grafico(spec: dict):
    try:
        index = pd.to_datetime(spec["x"])
    except (ValueError, TypeError):
        index = spec["x"]
    df = pd.DataFrame(spec["series"], index=index)
    df.index.name = "fecha"
    df = df.reset_index().melt(id_vars="fecha", var_name="serie", value_name="valor")
    draw = px.bar if spec["tipo"] == "bar" else px.line
    fig = draw(df, x="fecha", y="valor", color="serie", title=spec["titulo"], template="plotly_dark",
               color_discrete_sequence=["#1D9E75", "#378ADD", "#EF9F27", "#D4537E", "#7F77DD"])
    fig.update_layout(legend_title_text="", xaxis_title="", yaxis_title="", height=420,
                      margin={"t": 60, "b": 10}, paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)")
    # Marcas y líneas: las calcula la API sobre los datos, la UI solo las dibuja.
    for marca in spec.get("marcas", []):
        fig.add_scatter(x=[marca["x"]], y=[marca["y"]], mode="markers", showlegend=False, hoverinfo="skip",
                        marker={"size": 11, "color": "#E24B4A", "line": {"width": 2, "color": "white"}})
        fig.add_annotation(x=marca["x"], y=marca["y"], text=marca["texto"], showarrow=True, arrowhead=2, ay=-40,
                           bgcolor="rgba(0,0,0,0.7)", font={"color": "white", "size": 12})
    for linea in spec.get("lineas", []):
        fig.add_hline(y=linea["y"], line_dash="dot", line_color="#888780",
                      annotation_text=linea["texto"], annotation_position="top left")
    return fig


def mostrar(mensaje: dict) -> None:
    avatar = "🧑" if mensaje["rol"] == "user" else "💵"
    with st.chat_message(mensaje["rol"], avatar=avatar):
        st.markdown(mensaje["texto"])
        for i, spec in enumerate(mensaje.get("graficos") or []):
            st.plotly_chart(grafico(spec), use_container_width=True, key=f"{id(mensaje)}-{i}")
        if mensaje.get("sql"):
            with st.expander("Ver cómo lo calculó (SQL)"):
                for sql in mensaje["sql"]:
                    st.code(sql, language="sql")
        if mensaje.get("detalle"):
            st.caption(mensaje["detalle"])


if "historial" not in st.session_state:
    st.session_state.historial = []

for mensaje in st.session_state.historial:
    mostrar(mensaje)

if not st.session_state.historial:
    st.markdown("**Probá con alguna de estas:**")
    columnas = st.columns(2)
    for i, texto in enumerate(SUGERENCIAS):
        if columnas[i % 2].button(texto, use_container_width=True):
            st.session_state.pendiente = texto
            st.rerun()

pregunta = st.chat_input("Preguntá sobre el dólar…") or st.session_state.pop("pendiente", None)
if pregunta:
    pregunta_msg = {"rol": "user", "texto": pregunta}
    mostrar(pregunta_msg)
    with st.spinner("Consultando los datos…"):
        try:
            r = requests.post(f"{API_URL}/preguntar", json={"pregunta": pregunta}, timeout=120)
            r.raise_for_status()
            data = r.json()
            segundos = float(r.headers.get("x-latency-ms", 0)) / 1000
            partes = [f"{segundos:.1f} s", f"herramientas: {', '.join(data['herramientas'])}"]
            if data.get("tokens"):
                partes.append(f"{data['tokens']:,} tokens".replace(",", "."))
            respuesta_msg = {"rol": "assistant", "texto": data["respuesta"], "graficos": data.get("graficos"),
                             "sql": data.get("sql"), "detalle": " · ".join(partes)}
        except requests.RequestException:
            respuesta_msg = {"rol": "assistant", "texto": "No pude conectarme con el servicio. Probá de nuevo."}
    mostrar(respuesta_msg)
    st.session_state.historial += [pregunta_msg, respuesta_msg]
