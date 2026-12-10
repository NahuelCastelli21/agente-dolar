def test_precio_actual(agent, db):
    venta = db.query("SELECT venta FROM cotizaciones WHERE casa = 'blue' ORDER BY fecha DESC LIMIT 1")["filas"][0][0]
    r = agent.answer("¿A cuánto está el dólar blue?")
    assert r["estado"] == "ok"
    assert f"{venta:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".") in r["respuesta"]


def test_maximo_trae_grafico(agent):
    r = agent.answer("¿Cuál fue el máximo del oficial en 2025?")
    assert r["graficos"] and r["graficos"][0]["series"]["oficial"]
    assert "crear_grafico" in r["herramientas"]


def test_sin_datos_otra_moneda(agent):
    assert agent.answer("¿Cuánto vale el euro?")["estado"] == "sin_datos"


def test_sin_datos_fuera_de_rango(agent):
    assert agent.answer("máximo del blue en 2010")["estado"] == "sin_datos"
