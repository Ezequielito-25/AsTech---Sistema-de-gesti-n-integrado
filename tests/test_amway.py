"""Amway: recordatorio de recompra y meta de puntos."""
from datetime import date

from amway import datos as adb
from amway import recompra

HOY = date(2026, 12, 10)


def _linea(clave, dias_atras, categoria="Nutrición", cantidad=1, dura=None, producto="Double X"):
    return {"clave": clave, "nombre": clave.split(":")[1].title(), "telefono": "2914005566",
            "fecha": date.fromordinal(HOY.toordinal() - dias_atras).isoformat(), "producto": producto,
            "cantidad": cantidad, "categoria": categoria, "dura_dias": dura}


def test_recompra_quien_aparece():
    lineas = [_linea("cliente:ana", 28),                     # se le termina en 2 días
              _linea("cliente:beto", 40),                    # se le terminó hace 10
              _linea("cliente:caro", 10),                    # faltan 20: todavía no
              _linea("cliente:dani", 50, cantidad=2),        # 2 unidades: faltan 10
              _linea("cliente:eli", 200),                    # hace mucho: ya no
              _linea("cliente:fede", 28, dura=0)]            # duración 0: no se recompra
    lista = recompra.calcular(lineas, [], HOY)
    assert [p["nombre"] for p in lista] == ["Beto", "Ana"]  # el más urgente primero
    assert [x["faltan"] for x in lista[1]["productos"]] == [2]


def test_recompra_duracion_por_categoria():
    assert recompra.duracion({"categoria": "Belleza", "dura_dias": None}) == 60
    assert recompra.duracion({"categoria": "Otra", "dura_dias": None}) == recompra.DURACION_POR_DEFECTO
    assert recompra.duracion({"categoria": "Belleza", "dura_dias": 15}) == 15


def test_recompra_ya_contactado_hasta_el_proximo_pedido():
    lineas = [_linea("cliente:ana", 28)]
    contactada = [{"clave": "cliente:ana", "fecha": "2026-12-09T10:00:00"}]
    assert recompra.calcular(lineas, contactada, HOY) == []
    viejo = [{"clave": "cliente:ana", "fecha": "2026-11-01T10:00:00"}]   # contacto anterior a la compra
    assert len(recompra.calcular(lineas, viejo, HOY)) == 1


def test_recompra_con_pedidos_en_la_base():
    from comun.db import conectar
    con = conectar()
    pid = con.execute("""INSERT INTO amway_pedidos (fecha, persona_tipo, nombre, telefono, creado)
                         VALUES (?, 'cliente', 'Ana', '2914005566', '2026-01-01') RETURNING id""",
                      (date.fromordinal(date.today().toordinal() - 40).isoformat(),)).fetchone()["id"]
    con.execute("INSERT INTO amway_pedido_items (pedido_id, producto, cantidad) VALUES (?, 'Double X', 1)", (pid,))
    con.commit()
    con.close()
    lista = recompra.para_ofrecer()
    assert [p["nombre"] for p in lista] == ["Ana"]           # sin categoría: 45 días → se le termina en 5
    recompra.marcar_contactado(lista[0]["clave"])
    assert recompra.para_ofrecer() == []


def test_meta_de_puntos_se_arrastra():
    assert adb.meta_puntos(2026, 12) is None
    adb.guardar_meta_puntos(2026, 10, 800)
    adb.guardar_meta_puntos(2026, 12, 1000)
    assert (adb.meta_puntos(2026, 11), adb.meta_puntos(2026, 12), adb.meta_puntos(2027, 3)) == (800, 1000, 1000)


def test_ritmo_de_la_meta():
    ratio, faltan, dias, por_dia, va_bien = adb.ritmo_meta(300, 1000, HOY, 2026, 12)
    assert (round(ratio, 2), faltan, dias, round(por_dia, 1), va_bien) == (0.3, 700, 22, 31.8, True)
    assert adb.ritmo_meta(0, 1000, HOY, 2026, 12)[4] is False
    assert adb.ritmo_meta(500, 1000, HOY, 2026, 11)[2] == 0          # mes terminado
