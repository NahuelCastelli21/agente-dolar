"""ClaudeAgent con un cliente falso: prueba el loop de tool use sin red ni tokens."""
import sys
import types

from agente_dolar.config import Config


def block(**kw):
    return types.SimpleNamespace(**kw)


class FakeMessages:
    def __init__(self):
        self.calls = []

    def create(self, messages, **kwargs):
        self.calls.append(list(messages))  # copia: la lista original sigue creciendo
        usage = block(input_tokens=100, output_tokens=20)
        step = len(self.calls)
        if step == 1:  # primero intenta algo prohibido
            return block(stop_reason="tool_use", usage=usage, content=[
                block(type="tool_use", id="t1", name="consultar_sql", input={"sql": "DROP TABLE cotizaciones"})])
        if step == 2:  # recibe el error y corrige
            serie = "SELECT fecha, venta AS blue FROM cotizaciones WHERE casa = 'blue' ORDER BY fecha"
            return block(stop_reason="tool_use", usage=usage, content=[
                block(type="thinking"),
                block(type="tool_use", id="t2", name="crear_grafico", input={"sql": serie, "titulo": "Blue"}),
                block(type="tool_use", id="t3", name="crear_grafico", input={"sql": serie, "titulo": "Otro"})])
        final = block(type="text", text="Listo, ahí va el gráfico.")
        return block(stop_reason="end_turn", usage=usage, content=[final])


def test_loop_de_tool_use(db_path, db, monkeypatch):
    fake = FakeMessages()
    module = types.ModuleType("anthropic")
    module.Anthropic = lambda: block(messages=fake)
    monkeypatch.setitem(sys.modules, "anthropic", module)
    from agente_dolar.agent import ClaudeAgent

    result = ClaudeAgent(Config(db_path=db_path), db).answer("graficame el blue")
    tool_result = fake.calls[1][-1]["content"][0]
    assert tool_result["is_error"] is True  # el DROP no se ejecutó
    assert [g["titulo"] for g in result["graficos"]] == ["Blue", "Otro"]  # pidió dos gráficos, vuelven dos
    assert result["respuesta"] == "Listo, ahí va el gráfico."
    assert result["tokens"] == 360
    assert db.query("SELECT COUNT(*) FROM cotizaciones")["filas"][0][0] > 0
