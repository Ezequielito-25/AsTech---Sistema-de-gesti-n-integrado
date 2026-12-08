"""Cada pantalla se dibuja sin errores (con el simulador de Streamlit) y los botones clave funcionan."""
from datetime import date
from unittest import mock

import pytest

from tests.ayuda import correr_pantalla

SECCIONES_ASTECH = ["📦 Productos", "👤 Clientes y operaciones", "🔧 Taller", "💰 Caja", "📊 Estadísticas",
                    "🧾 Presupuestos"]
SECCIONES_AMWAY = ["🧾 Pedidos", "📦 Stock", "📅 Ventas del mes", "👥 Clientes", "🤝 Asociados", "🧴 Catálogo",
                   "📊 Resumen anual"]


@pytest.fixture(autouse=True)
def sin_internet():
    """El dólar no se consulta en las pruebas: se usa una cotización fija."""
    from astech import dolar
    fijo = {"blue": {"venta": 1660.0, "compra": 1640.0, "actualizado": None},
            "oficial": {"venta": 1645.0, "compra": 1595.0, "actualizado": None}}
    with mock.patch.object(dolar, "cotizaciones", return_value=fijo):
        yield


def _sin_errores(at):
    assert [e.value for e in at.exception] == []


@pytest.mark.parametrize("seccion", SECCIONES_ASTECH)
def test_astech(seccion, cliente_astech):
    _sin_errores(correr_pantalla("from astech import pantalla\npantalla.render()", {"astech_seccion": seccion}))


@pytest.mark.parametrize("seccion", SECCIONES_AMWAY)
def test_amway(seccion):
    _sin_errores(correr_pantalla("from amway import pantalla\npantalla.render()", {"amway_seccion": seccion}))


def test_finanzas():
    _sin_errores(correr_pantalla("from finanzas import pantalla\npantalla.render()"))


def test_inicio():
    _sin_errores(correr_pantalla("from comun import estilo, ui\nestilo.aplicar()\n"
                                 "ui.pantalla_inicio(al_elegir=lambda c: None, al_salir=lambda: None)"))


def test_guardar_mes_actualiza_el_check_con_un_solo_toque():
    import pandas as pd
    from finanzas import datos as d
    hoy = date.today()
    d.reemplazar_tabla("fijos", hoy.year, hoy.month, pd.DataFrame(
        {"concepto": ["Luz"], "vence_dia": [28], "monto": [5000], "pagado": [False], "cuota_id": [None]}))
    at = correr_pantalla(f"from finanzas import pantalla\npantalla._pantalla_mes({hoy.year}, {hoy.month})")
    at.session_state[f"ed_fij_{hoy.year}_{hoy.month}_0"] = {"edited_rows": {0: {"pagado": True}},
                                                           "added_rows": [], "deleted_rows": []}
    [b for b in at.button if "Guardar mes" in b.label][0].click()
    at.run()
    _sin_errores(at)
    assert d.listar_df("fijos", hoy.year, hoy.month)["pagado"].tolist() == [True]
    assert at.session_state[f"mes_version_{hoy.year}_{hoy.month}"] == 1      # la tabla se rearmó


def test_registrar_reparacion_desde_el_formulario(cliente_astech):
    from astech import datos as db
    at = correr_pantalla("from astech import pantalla\npantalla.render()",
                         {"astech_seccion": "👤 Clientes y operaciones"})
    at.radio(key="op_tipo_0").set_value("Reparación / servicio técnico").run()
    at.text_area(key="op_desc_0").set_value("No carga")
    at.text_input(key="op_eq_0_equipo").set_value("Tablet Samsung")
    at.button(key="op_guardar_0").click().run()
    _sin_errores(at)
    assert [o["equipo"] for o in db.ordenes_en_taller()] == ["Tablet Samsung"]
    assert any("Comprobante" in b.proto.label for b in at.get("download_button"))


def test_caja_agregar_gasto_y_cerrar():
    from astech import datos as db
    at = correr_pantalla("from astech import pantalla\npantalla.render()", {"astech_seccion": "💰 Caja"})
    [n for n in at.number_input if n.label == "Pesos"][0].set_value(2500)
    [s for s in at.selectbox if s.label == "Movimiento"][0].set_value("gasto")
    [b for b in at.button if b.label == "Agregar a la caja"][0].click().run()
    _sin_errores(at)
    assert [(m["tipo"], m["ars"]) for m in db.movimientos_caja(date.today())] == [("gasto", 2500)]
    assert any("−\\$ 2.500" in m.value or "2.500" in m.value for m in at.markdown)
    [b for b in at.button if "Cerrar caja" in b.label][0].click().run()
    _sin_errores(at)
    assert db.obtener_cierre(date.today())["esperado_ars"] == -2500


def test_historial_en_la_ficha_del_cliente(cliente_astech):
    from astech import datos as db
    db.registrar_operacion("reparacion", cliente_astech, date.today(), "No enciende", 15000, 0, 0, 0,
                           equipo={"equipo": "Notebook HP"})
    at = correr_pantalla("from astech import pantalla\npantalla.render()",
                         {"astech_seccion": "👤 Clientes y operaciones"})
    _sin_errores(at)
    assert any("Historial de Ana Gómez" in m.value for m in at.markdown)
    assert any("Notebook HP" in i.value for i in at.info)
    assert [m.label for m in at.metric][:3] == ["Compras (0)", "Reparaciones (1)", "Debe"]
