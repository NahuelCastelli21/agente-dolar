"""Página de experiencia con el agente del dólar adentro del caso 1.

Desde la raíz del repo (donde está data/cotizaciones.db y el .env):
    streamlit run ui/portafolio.py

Usa el agente en el mismo proceso: no hace falta levantar la API.
Para que responda con Claude, en el .env: AGENT_BACKEND=claude y ANTHROPIC_API_KEY=...
"""
import sys
import time
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

GITHUB = "https://github.com/NahuelCastelli21/agente-dolar"
SUGERENCIAS = [
    "¿A cuánto está el dólar blue?",
    "¿Cuál fue el máximo del blue este año?",
    "¿Cuál es la brecha entre el blue y el oficial?",
    "Compará el oficial, el MEP y el blue en 2026",
]

st.set_page_config(page_title="Nahuel Castelli · De la pregunta a la decisión", page_icon="📈", layout="centered")
st.markdown(
    """
    <style>
      .block-container {max-width: 860px; padding-top: 2rem;}
      h1.t {font-family: Georgia, serif; font-size: 2.4rem; line-height: 1.15; margin: 0 0 .5rem;}
      p.lead {font-family: Georgia, serif; font-size: 1.25rem; color: #5B6475; margin: 0;}
      .meta {font-size: .9rem; color: #5B6475; margin-top: 1rem;}
      .tag {font-size: .75rem; letter-spacing: .08em; text-transform: uppercase; color: #F26A21; font-weight: 700;
            margin-top: 2.5rem;}
      h2.c {font-family: Georgia, serif; font-size: 1.7rem; margin: .2rem 0 .8rem;}
      p.txt {font-family: Georgia, serif; font-size: 1.1rem; line-height: 1.6;}
      h3.s {font-size: .85rem; text-transform: uppercase; letter-spacing: .06em; color: #5B6475;
            margin: 1.4rem 0 .5rem;}
      .flow {display: flex; flex-wrap: wrap; align-items: stretch; margin: .5rem 0;}
      .step {background: #fff; border: 1.5px solid #14213D; border-radius: 10px; padding: 8px 12px; font-size: .85rem;
             max-width: 170px; min-width: 120px;}
      .step small {display: block; color: #5B6475; font-size: .75rem; margin-top: 2px;}
      .step.hl {border-color: #F26A21; background: #FFF1E8;}
      .arrow {align-self: center; padding: 0 8px; color: #F26A21; font-size: 1.3rem;}
      .chips {display: flex; gap: 8px; flex-wrap: wrap; margin-top: .6rem;}
      .chip {font-size: .78rem; border: 1px solid #E4E7EC; background: #fff; border-radius: 999px; padding: 3px 11px;}
      .kpis {display: flex; gap: 12px; flex-wrap: wrap; margin: 1.2rem 0;}
      .kpi {background: #FFF1E8; border-radius: 10px; padding: 10px 16px; min-width: 120px;}
      .kpi b {display: block; font-size: 1.6rem; color: #F26A21;}
      .kpi span {font-size: .8rem; color: #5B6475;}
      .repo {font-size: .9rem; margin: .8rem 0;}
      .repo a {color: #F26A21; font-weight: 700; text-decoration: none;}
      .nota {font-size: .8rem; color: #5B6475; margin-top: 3rem;}
      hr.sep {border: 0; border-top: 1px solid #E4E7EC; margin: 2.5rem 0 0;}
      footer {visibility: hidden;}
    </style>
    """,
    unsafe_allow_html=True,
)


# ---------- piezas de HTML ----------
def flow(steps: list[tuple]) -> str:
    """steps: (titulo, subtitulo) o (titulo, subtitulo, True) para resaltar."""
    partes = []
    for i, s in enumerate(steps):
        hl = " hl" if len(s) > 2 and s[2] else ""
        flecha = '<div class="arrow">→</div>' if i else ""
        partes.append(f'{flecha}<div class="step{hl}">{s[0]}<small>{s[1]}</small></div>')
    return f'<div class="flow">{"".join(partes)}</div>'


def chips(items: list[str]) -> str:
    return '<div class="chips">' + "".join(f'<span class="chip">{x}</span>' for x in items) + "</div>"


def kpis(items: list[tuple]) -> str:
    celdas = "".join(f'<div class="kpi"><b>{v}</b><span>{t}</span></div>' for v, t in items)
    return f'<div class="kpis">{celdas}</div>'


def cabecera(tag: str, titulo: str, texto: str) -> str:
    return f'<div class="tag">{tag}</div><h2 class="c">{titulo}</h2><p class="txt">{texto}</p>'


def sub(texto: str) -> str:
    return f'<h3 class="s">{texto}</h3>'


# ---------- agente del dólar (en el mismo proceso) ----------
@st.cache_resource
def agente():
    from agente_dolar.agent import get_agent

    return get_agent()


def grafico(spec: dict):
    try:
        index = pd.to_datetime(spec["x"])
    except (ValueError, TypeError):
        index = spec["x"]
    df = pd.DataFrame(spec["series"], index=index)
    df.index.name = "fecha"
    df = df.reset_index().melt(id_vars="fecha", var_name="serie", value_name="valor")
    draw = px.bar if spec["tipo"] == "bar" else px.line
    fig = draw(df, x="fecha", y="valor", color="serie", title=spec["titulo"],
               color_discrete_sequence=["#F26A21", "#14213D", "#1D9E75", "#378ADD", "#7F77DD"])
    fig.update_layout(legend_title_text="", xaxis_title="", yaxis_title="", height=380, margin={"t": 60, "b": 10})
    for marca in spec.get("marcas", []):
        fig.add_scatter(x=[marca["x"]], y=[marca["y"]], mode="markers", showlegend=False, hoverinfo="skip",
                        marker={"size": 11, "color": "#E24B4A", "line": {"width": 2, "color": "white"}})
        fig.add_annotation(x=marca["x"], y=marca["y"], text=marca["texto"], showarrow=True, arrowhead=2, ay=-40,
                           bgcolor="rgba(0,0,0,0.7)", font={"color": "white", "size": 12})
    for linea in spec.get("lineas", []):
        fig.add_hline(y=linea["y"], line_dash="dot", line_color="#888780",
                      annotation_text=linea["texto"], annotation_position="top left")
    return fig


def mostrar(mensaje: dict, clave: str) -> None:
    with st.chat_message(mensaje["rol"], avatar="🧑" if mensaje["rol"] == "user" else "💵"):
        st.markdown(mensaje["texto"])
        for i, spec in enumerate(mensaje.get("graficos") or []):
            st.plotly_chart(grafico(spec), use_container_width=True, key=f"{clave}-{i}")
        if mensaje.get("sql"):
            with st.expander("Ver cómo lo calculó (SQL)"):
                for sql in mensaje["sql"]:
                    st.code(sql, language="sql")
        if mensaje.get("detalle"):
            st.caption(mensaje["detalle"])


def agente_en_vivo() -> None:
    st.markdown(sub("Probalo: el mismo patrón, en vivo"), unsafe_allow_html=True)
    st.markdown(
        '<p class="txt" style="font-size:1rem">Preguntale al agente por el dólar en Argentina. '
        "Escribe el SQL, lo ejecuta en solo lectura, arma el gráfico y te muestra la consulta.</p>",
        unsafe_allow_html=True,
    )
    try:
        ag = agente()
    except Exception as error:  # falta la base (python -m agente_dolar.etl) o la clave en el .env
        st.error(f"No pude iniciar el agente: {error}")
        return
    backend = "Claude con tool use" if type(ag).__name__ == "ClaudeAgent" else "agente por reglas (offline, sin Claude)"
    st.caption(f"Motor: {backend} · Datos: {ag.db.fuente()}")

    if "historial" not in st.session_state:
        st.session_state.historial = []
    with st.container(border=True):
        for n, m in enumerate(st.session_state.historial):
            mostrar(m, f"h{n}")
        if not st.session_state.historial:
            columnas = st.columns(2)
            for i, texto in enumerate(SUGERENCIAS):
                if columnas[i % 2].button(texto, use_container_width=True, key=f"sug{i}"):
                    st.session_state.pendiente = texto
        with st.form("preguntar", clear_on_submit=True):
            escrita = st.text_input("Tu pregunta", placeholder="Ej: ¿cuál fue el mínimo del MEP en 2026?",
                                    label_visibility="collapsed")
            enviado = st.form_submit_button("Preguntar")
    pregunta = st.session_state.pop("pendiente", None) or (escrita if enviado and escrita.strip() else None)
    if pregunta:
        t0 = time.perf_counter()
        with st.spinner("Consultando los datos…"):
            try:
                r = ag.answer(pregunta)
                partes = [f"{time.perf_counter() - t0:.1f} s", f"herramientas: {', '.join(r['herramientas']) or '-'}"]
                if r.get("tokens"):
                    partes.append(f"{r['tokens']:,} tokens".replace(",", "."))
                respuesta = {"rol": "assistant", "texto": r["respuesta"], "graficos": r.get("graficos"),
                             "sql": r.get("sql"), "detalle": " · ".join(partes)}
            except Exception as error:  # la demo no se cae delante del entrevistador
                respuesta = {"rol": "assistant", "texto": f"No pude responder esta vez ({type(error).__name__})."}
        st.session_state.historial += [{"rol": "user", "texto": pregunta}, respuesta]
        st.rerun()


# ---------- encabezado ----------
st.markdown(
    """
    <div class="tag" style="margin-top:0">Estrategia de datos &amp; IA aplicada al negocio</div>
    <h1 class="t">De la pregunta de negocio a la decisión.</h1>
    <p class="lead">Cuatro casos de éxito donde lo hice, y una versión chica que podés probar acá mismo.</p>
    <div class="meta">Nahuel Castelli · +10 años en Data &amp; Analytics · Buenos Aires</div>
    """,
    unsafe_allow_html=True,
)

# ---------- caso 1 ----------
st.markdown(
    cabecera(
        "Caso 1 · ITTI · fintech",
        "Un asistente de IA que responde preguntas de negocio, sin esperar al equipo de datos",
        "Más de diez empresas del ecosistema pedían reportes y datos al equipo de analytics. Cada pedido pasaba por "
        "una cola: ticket, SQL, reporte. Mi objetivo fue acortar el camino entre la pregunta y la decisión.",
    )
    + sub("Cómo se hizo")
    + flow([("Pregunta de negocio", "lenguaje natural"), ("Orquestador", "LangGraph + Claude", True),
            ("Tool use: SQL", "Amazon Athena, solo lectura"), ("Agente revisor", "valida antes de responder", True),
            ("Entrega", "Chat · análisis · gráficos · tablas")])
    + chips(["LangGraph", "Claude (tool use)", "Amazon Athena", "dbt (+100 modelos)", "Airflow", "Streamlit",
             "QuickSight", "Golden set + Langfuse"])
    + '<p class="txt" style="margin-top:1rem">Lo que lo hizo confiable: un agente revisor valida cada respuesta, '
      "acceso solo de lectura por rol, y un golden set de preguntas validado con negocio.</p>"
    + kpis([("+40", "usuarios"), ("+500", "preguntas semanales"), ("+10", "reportes semanales"),
            ("~-50%", "ciclo insight-to-decision*")])
    + f'<div class="repo">Versión chica en GitHub: <a href="{GITHUB}" target="_blank">agente-dolar</a> '
      "(mismo patrón, con datos públicos del dólar).</div>",
    unsafe_allow_html=True,
)
agente_en_vivo()

# ---------- caso 2 ----------
st.markdown(
    '<hr class="sep">'
    + cabecera(
        "Caso 2 · ITTI · crecimiento",
        "Anticipar quién compra y quién se va, y comprobar que funcionó",
        "Las campañas y las acciones comerciales se hacían sin criterio de prioridad. Armé dos modelos: uno de "
        "propensión de compra, para saber a quién ofrecerle, y uno de churn, para detectar a tiempo a los clientes "
        "que se iban a ir y actuar antes. Para comprobar que servían armé un marco de A/B testing: un grupo recibía "
        "la campaña guiada por los modelos y otro era el grupo control.",
    )
    + sub("Cómo se hizo")
    + flow([("Datos de clientes", "transacciones y uso"), ("Segmentación", "RFM + K-Means"),
            ("Propensión de compra", "a quién ofrecerle", True),
            ("Prevención de churn", "a quién retener a tiempo", True),
            ("A/B test", "campaña con modelo vs control"), ("Resultado", "más conversión, menos churn")])
    + chips(["Python", "scikit-learn", "XGBoost", "LightGBM", "MLflow", "QuickSight"])
    + kpis([("~+20%", "conversión vs control*"), ("~-12%", "churn*")]),
    unsafe_allow_html=True,
)

# ---------- caso 3 ----------
st.markdown(
    '<hr class="sep">'
    + cabecera(
        "Caso 3 · MEGA QM · mercado de capitales",
        "Fundar el área de Analytics y cambiar cómo decide la empresa",
        "Fui el fundador del equipo de Analytics. Empecé con un assessment de cada área para encontrar los puntos de "
        "dolor, ataqué primero quick wins de automatización y después los primeros tableros, siempre de la mano con "
        "los equipos comercial, de inversiones y de operaciones. Construí los modelos y las tablas: estructuré unos "
        "cien millones de filas de datos transaccionales para que se pudieran analizar. Más allá de las herramientas, "
        "impulsé la transformación digital y una cultura basada en datos.",
    )
    + "<ul><li><b>Comercial:</b> primeras acciones de cross-selling y upselling.</li>"
      "<li><b>Inversiones:</b> modelos de riesgo.</li>"
      "<li><b>Operaciones y finanzas:</b> automatización del cierre de caja y del cash management.</li></ul>"
    + sub("Cómo se hizo")
    + flow([("Assessment por área", "comercial · inversiones · operaciones", True),
            ("Puntos de dolor", "qué se hacía a mano"),
            ("Modelos y tablas", "~100 M de filas transaccionales estructuradas", True),
            ("Quick wins", "automatización de tareas"), ("KPI tree + tableros", "Power BI", True),
            ("Cultura data driven", "adopción en cada equipo")])
    + chips(["Modelos de datos", "SQL", "Python", "Airflow", "Power BI", "KPI tree", "Cross-selling",
             "Modelos de riesgo", "Cash management", "LangChain"])
    + kpis([("~-60%", "tareas ad hoc*"), ("90%", "adopción de KPIs"), ("+15", "dashboards")]),
    unsafe_allow_html=True,
)

# ---------- caso 4 ----------
st.markdown(
    '<hr class="sep">'
    + cabecera(
        "Caso 4 · Mindshare · consultora de datos",
        "Ser la consultora de datos del cliente",
        "En Mindshare trabajé como consultor de datos para clientes de toda Latinoamérica. El pedido de fondo siempre "
        "era el mismo: ¿dónde invertir y qué resultado esperar? Lo respondía con cuatro líneas de trabajo y lo "
        "llevaba al cliente con workshops y pitches, contando los datos como una historia, no como una tabla.",
    )
    + sub("Qué hacía")
    + flow([("Research de mercado", "Euromonitor · Admedia"), ("Proyecciones", "crecimiento de categoría y de mercado"),
            ("Métricas de campaña", "full funnel: branding → performance"),
            ("Marketing Mix Modeling", "qué inversión rinde más", True)])
    + sub("Cómo era un proyecto")
    + flow([("Brief del cliente", "objetivo de negocio"), ("Workshop", "requisitos y preguntas", True),
            ("Datos y research", "medios, ventas, mercado"), ("Modelo y tableros", "MMM · Tableau · Looker"),
            ("Recomendación", "dónde invertir"), ("Pitch", "data storytelling", True)])
    + chips(["Marketing Mix Modeling", "Robyn / Meridian / PyMC", "Euromonitor", "Admedia", "Tableau", "Looker",
             "Workshops", "Pitches"])
    + kpis([("~+15%", "ROI publicitario*"), ("3", "analistas a cargo"), ("LATAM", "clientes regionales")]),
    unsafe_allow_html=True,
)

# ---------- otros puntos del puesto ----------
st.markdown(
    '<hr class="sep"><div class="tag">Para el puesto</div>'
    '<h2 class="c">Otros puntos de la descripción donde ya lo hice</h2>'
    "<ul>"
    "<li><b>Workshops con cliente:</b> Mindshare</li>"
    "<li><b>Nexo entre negocio y equipo técnico:</b> ITTI, specs con KPIs y criterios de aceptación</li>"
    "<li><b>Data governance:</b> ITTI y Mindshare</li>"
    "<li><b>Gap analysis:</b> MEGA, assessment por área</li>"
    "<li><b>Manager de equipos:</b> 3 analistas a cargo en Mindshare; fundé el equipo en MEGA</li>"
    "<li><b>Cambio cultural:</b> MEGA, cultura data driven; ITTI, capacitación de usuarios</li>"
    "<li><b>Valor y ROI:</b> los cuatro casos</li>"
    "<li><b>Estrategia de datos e IA:</b> ITTI</li>"
    "<li><b>En camino:</b> Databricks (Free Edition + Genie)</li>"
    "</ul>"
    '<p class="nota">* Cifras aproximadas, estimadas comparando horas de tickets o grupo tratado contra control. '
    "Los diagramas son genéricos: no muestran datos ni sistemas de clientes.</p>",
    unsafe_allow_html=True,
)
