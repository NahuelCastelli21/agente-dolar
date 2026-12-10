import sqlite3

import pytest

from agente_dolar.tools import SQLRejected, build_chart, fmt_ars, validate_sql


@pytest.mark.parametrize("sql", [
    "DROP TABLE cotizaciones",
    "SELECT 1; DELETE FROM cotizaciones",
    "UPDATE cotizaciones SET venta = 0",
    "ATTACH DATABASE 'x.db' AS x",
])
def test_rechaza_sql_peligroso(sql):
    with pytest.raises(SQLRejected):
        validate_sql(sql)


def test_acepta_select_y_with():
    assert validate_sql("SELECT 1;") == "SELECT 1"
    assert validate_sql("WITH x AS (SELECT 1) SELECT * FROM x")


def test_la_conexion_es_de_solo_lectura(db):
    with pytest.raises(sqlite3.OperationalError), db._connect() as conn:
        conn.execute("DELETE FROM cotizaciones")


def test_grafico_formato_largo(db):
    result = db.query("SELECT fecha, casa, venta FROM cotizaciones WHERE fecha >= '2026-12-01' ORDER BY fecha")
    chart = build_chart(result, "t")
    assert set(chart["series"]) >= {"blue", "oficial"}
    assert len(chart["x"]) == len(chart["series"]["blue"])


def test_formato_argentino():
    assert fmt_ars(1234.5) == "$1.234,50"


def test_destacar_calcula_maximo_y_promedio(db):
    result = db.query("SELECT fecha, venta AS blue FROM cotizaciones WHERE casa = 'blue' ORDER BY fecha")
    maximo = max(r[1] for r in result["filas"])
    chart = build_chart(result, "t", destacar=["maximo", "promedio"])
    assert chart["marcas"][0]["y"] == maximo
    assert chart["marcas"][0]["texto"].startswith("Máx $")
    assert chart["lineas"][0]["texto"].startswith("Promedio $")


def test_anotaciones_en_fechas_inexistentes_se_ignoran(db):
    result = db.query("SELECT fecha, venta AS blue FROM cotizaciones WHERE casa = 'blue' ORDER BY fecha")
    primera = result["filas"][0][0]
    notas = [{"fecha": primera, "texto": "Inicio"}, {"fecha": "1999-01-01", "texto": "Inventada"}]
    chart = build_chart(result, "t", anotaciones=notas)
    assert [m["texto"] for m in chart["marcas"]] == ["Inicio"]
