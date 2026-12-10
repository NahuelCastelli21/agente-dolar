import pytest

from agente_dolar.agent import LocalAgent
from agente_dolar.config import Config
from agente_dolar.etl import load, sample_data
from agente_dolar.tools import Database


@pytest.fixture
def db_path(tmp_path):
    path = str(tmp_path / "cotizaciones.db")
    load(sample_data(), path, "ejemplo sintético")
    return path


@pytest.fixture
def db(db_path):
    return Database(db_path)


@pytest.fixture
def agent(db_path, db):
    return LocalAgent(Config(db_path=db_path), db)
