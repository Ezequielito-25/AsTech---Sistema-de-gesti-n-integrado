"""Amway: cumpleaños de clientes y asociados, y pedido sugerido a la empresa."""
from datetime import date, timedelta

import pytest

from amway import cumpleanos
from amway import datos as adb
from amway import datos_pedidos as dp
from comun.db import conectar
from tests.ayuda import correr_pantalla

HOY = date.today()


@pytest.mark.parametrize("dia, mes, hoy, esperado", [
    (16, 12, date(2026, 12, 16), date(2026, 12, 16)),     # hoy
    (2, 1, date(2026, 12, 30), date(2027, 1, 2)),         # pasa el año
    (29, 2, date(2027, 2, 1), date(2027, 2, 28)),         # 29/2 en año no bisiesto
    (29, 2, date(2028, 2, 1), date(2028, 2, 29)),
    (10, 3, date(2026, 3, 11), date(2027, 3, 10)),        # ya pasó: el del año que viene
])
def test_proximo_cumpleanos(dia, mes, hoy, esperado):
    assert cumpleanos.proximo(dia, mes, hoy) == esperado


def test_cumpleanos_de_clientes_y_asociados_y_aviso_en_el_inicio():
    from comun import avisos
    hoy_ = HOY
    manana = HOY + timedelta(days=1)
    lejos = HOY + timedelta(days=20)
    ana = dp.agregar_cliente("Ana Gómez", "2914005566")
    beto = dp.agregar_cliente("Beto Ruiz", "2914005577")
    adb.alta_asociado("Carla Díaz", "2914005588", None, None, HOY, None, None)
    carla = adb.buscar_asociados("Carla")[0]["id"]
    cumpleanos.guardar("cliente", ana, hoy_.day, hoy_.month)
    cumpleanos.guardar("asociado", carla, manana.day, manana.month)
    cumpleanos.guardar("cliente", beto, lejos.day, lejos.month)
    assert cumpleanos.leer("cliente", ana) == (hoy_.day, hoy_.month)
    assert [(p["nombre"], p["en_dias"]) for p in cumpleanos.proximos(HOY)] == [("Ana Gómez", 0), ("Carla Díaz", 1)]
    assert len(cumpleanos.proximos(HOY, dias=30)) == 3
    textos = [a["texto"] for a in avisos.calcular(HOY)["amway"]]
    assert "🎂 Hoy es el cumpleaños de Ana Gómez" in textos and "🎈 Carla Díaz cumple años mañana" in textos
    assert "Feliz cumpleaños, Ana" in cumpleanos.mensajes(cumpleanos.proximos(HOY)[0])[0][1]
    cumpleanos.guardar("cliente", ana, None, 5)            # incompleto: se borra
    assert cumpleanos.leer("cliente", ana) == (None, None)


def _producto(nombre, costo=1000, puntos=2.5):
    con = conectar()
    pid = con.execute("INSERT INTO amway_productos (nombre, precio_empresario, puntos, creado) VALUES (?, ?, ?, ?) RETURNING id",
                      (nombre, costo, puntos, HOY.isoformat())).fetchone()["id"]
    con.commit()
    con.close()
    return pid


def _movimiento(pid, tipo, cantidad, dias_atras=10):
    con = conectar()
    con.execute("INSERT INTO amway_movimientos (producto_id, fecha, tipo, cantidad, creado) VALUES (?, ?, ?, ?, ?)",
                (pid, (HOY - timedelta(days=dias_atras)).isoformat(), tipo, cantidad, HOY.isoformat()))
    con.commit()
    con.close()


def test_pedido_sugerido():
    adb.crear_tablas()
    double_x = _producto("Double X")
    pasta = _producto("Pasta dental", costo=None)
    _producto("Nunca se vendió")
    viejo = _producto("Se vendió hace mucho")
    _movimiento(double_x, "compra", 10, 80)
    _movimiento(double_x, "venta", -9, 20)        # 9 en 3 meses = 3 por mes; quedan 1 en stock
    _movimiento(pasta, "compra", 2, 60)
    _movimiento(pasta, "venta", -2, 5)
    _movimiento(viejo, "compra", 5, 400)
    _movimiento(viejo, "venta", -5, 200)          # fuera de los 3 meses: no cuenta
    dp.registrar_pedido(HOY, "cliente", None, "Ana", None, None,
                        [{"producto_id": pasta, "producto": "Pasta dental", "cantidad": 3, "precio": 2000,
                          "costo": None, "puntos": 1}])                     # no hay stock: 3 "a comprar"
    filas = {f["producto"]: f for f in dp.pedido_sugerido(HOY, cobertura_dias=30)}
    assert set(filas) == {"Double X", "Pasta dental"}
    assert filas["Double X"]["por_mes"] == 3.0 and filas["Double X"]["stock"] == 1
    assert filas["Double X"]["reponer"] == 2 and filas["Double X"]["sugerido"] == 2
    p = filas["Pasta dental"]
    assert p["para_pedidos"] == 3 and p["reponer"] == 1 and p["sugerido"] == 4 and p["costo"] is None
    assert dp.pedido_sugerido(HOY)[0]["producto"] == "Pasta dental"       # primero lo que esperan los clientes
    assert {f["producto"]: f["sugerido"] for f in dp.pedido_sugerido(HOY, cobertura_dias=60)}["Double X"] == 5


@pytest.mark.parametrize("estado", [{"amway_seccion": "📦 Stock", "stock_pestana": "🧠 Pedido sugerido"},
                                    {"amway_seccion": "👥 Clientes", "cli_pestana": "🎂 Cumpleaños"},
                                    {"amway_seccion": "🤝 Asociados"}])
def test_pantallas(estado):
    at = correr_pantalla("from amway import pantalla\npantalla.render()", estado)
    assert not at.exception
