"""AsTech: operaciones, pagos y caja, stock, taller y dólar."""
from datetime import date, timedelta

import pytest

from astech import datos as db
from astech import dolar
from astech.pdf_orden import generar_comprobante
from astech.taller import mensajes_orden


def _producto(stock=3, usd=0):
    db.agregar_producto("Mouse Logitech", 20000, usd, None, stock=stock, stock_minimo=1)
    return db.listar_productos()[0]["id"]


def _vender(cliente, pid, cantidad, pagado=0, medio="efectivo"):
    return db.registrar_operacion("venta", cliente, date.today(), None, 20000 * cantidad, 0, pagado, 0,
                                  items=[{"producto_id": pid, "descripcion": "Mouse", "cantidad": cantidad,
                                          "precio_ars": 20000, "precio_usd": 0}], medio=medio)


def test_venta_descuenta_stock_sin_bajar_de_cero(cliente_astech):
    pid = _producto(stock=3)
    _vender(cliente_astech, pid, 2)
    p = db.listar_productos()[0]
    assert p["stock"] == 1 and db.bajo_stock(p)
    _vender(cliente_astech, pid, 5)
    assert db.listar_productos()[0]["stock"] == 0


def test_producto_sin_control_de_stock(cliente_astech):
    pid = _producto(stock=None)
    _vender(cliente_astech, pid, 2)
    p = db.listar_productos()[0]
    assert p["stock"] is None and not db.bajo_stock(p)
    db.sumar_stock(pid, 4)                                    # al ingresar mercadería empieza a contar
    assert db.listar_productos()[0]["stock"] == 4


def test_pagos_quedan_en_la_caja_y_no_se_pasan_de_la_deuda(cliente_astech):
    pid = _producto()
    op = _vender(cliente_astech, pid, 2, pagado=30000, medio="transferencia")
    assert db.registrar_pago(op, 50000, 0, "efectivo") == (10000, 0)     # debía 10.000
    assert db.registrar_pago(op, 5000, 0) == (0, 0)                      # ya no debe: no se anota
    pagos = db.pagos_del_dia(date.today())
    assert [(p["medio"], p["ars"]) for p in pagos] == [("transferencia", 30000), ("efectivo", 10000)]
    assert pagos[0]["cliente"] == "Ana Gómez" and pagos[0]["detalle"] == f"Venta #{op}"


def test_cierre_de_caja_se_puede_rehacer():
    hoy = date.today()
    db.cerrar_caja(hoy, 10000, 0, 9000, 0, "faltó cambio")
    db.cerrar_caja(hoy, 10000, 0, 10000, 0, "")
    c = db.obtener_cierre(hoy)
    assert (c["contado_ars"], c["nota"]) == (10000, None)


def test_ciclo_de_una_orden_de_reparacion(cliente_astech):
    op = db.registrar_operacion("reparacion", cliente_astech, date.today(), "No enciende", 0, 0, 0, 0,
                                equipo={"equipo": "Notebook Lenovo", "numero_serie": "ABC-1",
                                        "accesorios": "cargador", "garantia_dias": 30})
    o = db.obtener_orden(op)
    assert o["estado"] == "recibido" and [x["id"] for x in db.ordenes_en_taller()] == [op]
    assert db.actualizar_orden(op, "listo", "Notebook Lenovo", "ABC-1", "cargador", "Fuente", 30, 20000, 0)
    assert not db.actualizar_orden(op, "listo", "Notebook Lenovo", "ABC-1", "cargador", "Fuente", 30, 20000, 0)
    assert "ya está listo" in mensajes_orden(db.obtener_orden(op))[0][1]
    db.actualizar_orden(op, "entregado", "Notebook Lenovo", "ABC-1", "cargador", "Fuente", 30, 20000, 0)
    o = db.obtener_orden(op)
    assert db.garantia_hasta(o) == date.today() + timedelta(days=30)
    assert db.ordenes_en_taller() == [] and len(db.ordenes_entregadas()) == 1
    assert generar_comprobante(o)[:4] == b"%PDF"


def test_presupuesto_de_la_orden_no_baja_de_lo_pagado(cliente_astech):
    op = db.registrar_operacion("reparacion", cliente_astech, date.today(), "Pantalla", 10000, 0, 5000, 0,
                                equipo={"equipo": "Celular", "garantia_dias": 30})
    db.actualizar_orden(op, "diagnostico", "Celular", None, None, None, 30, 1000, 0)
    assert db.obtener_orden(op)["monto_ars"] == 5000


def test_dias_en_estado():
    o = {"estado_desde": (date.today() - timedelta(days=9)).isoformat(), "fecha": "2020-01-01"}
    assert db.dias_en_estado(o) == 9


@pytest.mark.parametrize("usd,cot,ajuste,red,esperado", [
    (20, 1660, 0, 100, 33200), (20, 1655, 0, 100, 33100), (10, 1660, 5, 1000, 18000), (1, 1660, 0, 1, 1660)])
def test_precio_en_pesos_desde_el_dolar(usd, cot, ajuste, red, esperado):
    assert dolar.precio_en_pesos(usd, cot, ajuste, red) == esperado


def test_preferencias():
    assert db.leer_config("dolar_casa", "blue") == "blue"
    db.guardar_config("dolar_casa", "oficial")
    db.guardar_config("dolar_casa", "bolsa")
    assert db.leer_config("dolar_casa") == "bolsa"


def test_efectivo_esperado_con_gastos_retiros_y_cambio(cliente_astech):
    hoy = date.today()
    pid = _producto()
    _vender(cliente_astech, pid, 1, pagado=20000, medio="efectivo")
    _vender(cliente_astech, pid, 1, pagado=20000, medio="transferencia")    # no entra al efectivo
    db.agregar_movimiento_caja(hoy, "inicio", 5000, 0, "cambio")
    db.agregar_movimiento_caja(hoy, "gasto", 3000, 0, "repuestos")
    db.agregar_movimiento_caja(hoy, "retiro", 1000, 10, "")
    movs = db.movimientos_caja(hoy)
    assert db.efectivo_esperado(db.pagos_del_dia(hoy), movs) == (20000 + 5000 - 3000 - 1000, -10)
    db.eliminar_movimiento_caja(movs[-1]["id"])
    assert db.efectivo_esperado(db.pagos_del_dia(hoy), db.movimientos_caja(hoy)) == (22000, 0)
    with pytest.raises(ValueError):
        db.agregar_movimiento_caja(hoy, "otro", 1, 0, "")


def test_historial_del_cliente(cliente_astech):
    pid = _producto()
    _vender(cliente_astech, pid, 2, pagado=40000)
    rep = db.registrar_operacion("reparacion", cliente_astech, date.today() - timedelta(days=3), "Pantalla",
                                 30000, 0, 10000, 0, equipo={"equipo": "Celular", "garantia_dias": 90})
    taller_op = db.registrar_operacion("reparacion", cliente_astech, date.today(), "No carga", 0, 0, 0, 0,
                                       equipo={"equipo": "Tablet"})
    db.actualizar_orden(rep, "entregado", "Celular", None, None, None, 90, 30000, 0)
    ops = db.operaciones_de_cliente(cliente_astech)
    assert [o["productos"] for o in ops if o["tipo"] == "venta"] == ["2 Mouse"]
    r = db.resumen_cliente(ops)
    assert (r["ventas"], r["reparaciones"], r["comprado_ars"], r["debe_ars"]) == (1, 2, 40000, 20000)
    assert [o["id"] for o in r["en_taller"]] == [taller_op]
    assert [o["garantia_hasta"] for o in r["garantias"]] == [date.today() + timedelta(days=90)]
    assert r["primera"] == (date.today() - timedelta(days=3)).isoformat()
