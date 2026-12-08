"""Reportes mensuales en PDF de los tres sistemas: se generan con datos y sin datos."""
from datetime import date

import pandas as pd
import pytest

HOY = date.today()


def _texto(pdf):
    pypdf = pytest.importorskip("pypdf")
    from io import BytesIO
    return " ".join(p.extract_text() for p in pypdf.PdfReader(BytesIO(pdf)).pages)


@pytest.mark.parametrize("modulo", ["astech.reporte", "amway.reporte"])
def test_reportes_sin_datos(modulo):
    import importlib
    pdf = importlib.import_module(modulo).generar(HOY.year, HOY.month)
    assert pdf[:4] == b"%PDF"


def test_reporte_astech_con_datos(cliente_astech):
    from astech import datos as db
    from astech import reporte
    db.agregar_producto("Mouse Logitech", 20000, 0, None, stock=1, stock_minimo=1)
    pid = db.listar_productos()[0]["id"]
    db.registrar_operacion("venta", cliente_astech, HOY, None, 40000, 0, 30000, 0, medio="transferencia",
                           items=[{"producto_id": pid, "descripcion": "Mouse Logitech", "cantidad": 2,
                                   "precio_ars": 20000, "precio_usd": 0}])
    db.registrar_operacion("reparacion", cliente_astech, HOY, "No enciende", 15000, 0, 0, 0,
                           equipo={"equipo": "Notebook Lenovo"})
    db.agregar_movimiento_caja(HOY, "gasto", 3000, 0, "repuestos")
    texto = _texto(reporte.generar(HOY.year, HOY.month))
    for esperado in ("Reporte mensual", "Mouse Logitech", "Notebook Lenovo", "Transferencia", "Gasto", "Ana Gómez"):
        assert esperado in texto


def test_reporte_amway_con_datos():
    from amway import datos as adb
    from amway import reporte
    from comun.db import conectar
    con = conectar()
    pid = con.execute("""INSERT INTO amway_pedidos (fecha, persona_tipo, nombre, creado)
                         VALUES (?, 'cliente', 'Beto', '2026-01-01') RETURNING id""", (HOY.isoformat(),)).fetchone()["id"]
    con.execute("""INSERT INTO amway_pedido_items (pedido_id, producto, cantidad, precio, costo, puntos)
                   VALUES (?, 'Double X', 2, 50000, 40000, 30)""", (pid,))
    con.commit()
    con.close()
    adb.guardar_meta_puntos(HOY.year, HOY.month, 1000)
    texto = _texto(reporte.generar(HOY.year, HOY.month))
    for esperado in ("Double X", "Meta de puntos", "Beto", "$ 20.000"):     # ganancia 2 x 10.000
        assert esperado in texto


def test_reporte_finanzas_con_datos():
    from finanzas import datos as d
    from finanzas.pantalla import _pdf_resumen
    d.reemplazar_tabla("ingresos", HOY.year, HOY.month, pd.DataFrame({"concepto": ["Sueldo"], "dia": [1], "monto": [1_000_000]}))
    d.reemplazar_tabla("fijos", HOY.year, HOY.month, pd.DataFrame(
        {"concepto": ["Alquiler"], "vence_dia": [5], "monto": [300_000], "pagado": [True], "cuota_id": [None]}))
    d.agregar_compra_en_cuotas("Heladera", 50000, 6, HOY.year, HOY.month, 10)
    d.agregar_meta("Vacaciones", 1_000_000, None, 250_000)
    texto = _texto(_pdf_resumen(HOY.year, HOY.month, d.resumen_mes(HOY.year, HOY.month), d.listar_gastos_df(HOY.year, HOY.month)))
    for esperado in ("Resumen mensual", "Alquiler", "Pagado", "Heladera", "Vacaciones", "25%"):
        assert esperado in texto
