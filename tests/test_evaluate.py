import pytest

from agente_dolar.evaluate import mcnemar_exact, parse_numbers


def test_parse_numeros_argentinos_y_con_punto():
    assert parse_numbers("de $1.244,10 a $1.464,65: +17,7%") == [1244.1, 1464.65, 17.7]
    assert parse_numbers("1234.56") == [1234.56]


def test_mcnemar():
    assert mcnemar_exact(2, 6) == pytest.approx(0.289, abs=0.001)
