from agente_dolar.etl import sample_data, transform


def test_transform_normaliza_fechas_y_descarta_incompletos():
    raw = [
        {"casa": "Blue", "fecha": "2026/12/04", "compra": 1, "venta": 2},
        {"casa": "oficial", "fecha": "2026-12-04T00:00:00", "venta": 3},
        {"casa": "blue", "fecha": "2026-12-05"},
    ]
    assert transform(raw) == [("2026-12-04", "blue", 1, 2.0), ("2026-12-04", "oficial", None, 3.0)]


def test_datos_de_ejemplo_son_reproducibles():
    assert sample_data()[:5] == sample_data()[:5]


def test_la_base_tiene_la_fuente(db):
    assert db.fuente() == "ejemplo sintético"
    assert "blue" in db.schema_text()
