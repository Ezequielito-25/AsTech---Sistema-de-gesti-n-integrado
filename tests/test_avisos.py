"""Avisos del inicio: la consulta única y el armado de cada aviso."""
from datetime import date, timedelta

import pandas as pd

from comun import avisos
from finanzas import datos as fdb

HOY = date.today()


def test_la_consulta_del_inicio_funciona_con_la_base_vacia():
    d = avisos._consultar(HOY)
    assert d["fi_sin_pagar"] == [] and d["at_listos"] == 0 and d["aw_recompra_lineas"] == []
    r = avisos.calcular.__wrapped__(HOY) if hasattr(avisos.calcular, "__wrapped__") else avisos.calcular(HOY)
    assert set(r) == {"astech", "finanzas", "amway"}


def test_vencimientos_de_finanzas():
    fake = {"fi_recurrentes": 5, "fi_recurrentes_ant": 0, "fi_sin_pagar": [
        {"concepto": "Luz", "dia": 5, "monto": 5000}, {"concepto": "Gas", "dia": 8, "monto": 3000},
        {"concepto": "Netflix", "dia": 10, "monto": 9000}, {"concepto": "Internet", "dia": 11, "monto": 20000},
        {"concepto": "Alquiler", "dia": 13, "monto": 1}, {"concepto": "Spotify", "dia": 20, "monto": 1},
        {"concepto": "Sin día", "dia": None, "monto": 1}]}
    textos = [a["texto"] for a in avisos._avisos_vencimientos(fake, date(2026, 12, 10), {})]
    assert textos == ["Vencido sin marcar pagado: Luz, Gas", "Netflix vence hoy", "Internet vence mañana",
                      "Alquiler vence en 3 días"]


def test_aviso_de_copiar_el_mes_anterior():
    hoy = date(2026, 12, 10)
    fdb.reemplazar_tabla("fijos", 2026, 11, pd.DataFrame({"concepto": ["Luz"], "vence_dia": [5], "monto": [1],
                                                          "pagado": [False], "cuota_id": [None]}))
    fdb.agregar_compra_en_cuotas("TV", 1000, 2, 2026, 12, 25)   # las cuotas no cuentan como "copiado"
    d = avisos._consultar(hoy)
    assert "Todavía no copiaste" in avisos._avisos_vencimientos(d, hoy, {})[0]["texto"]


def test_avisos_del_taller(cliente_astech):
    from astech import datos as db
    op = db.registrar_operacion("reparacion", cliente_astech, HOY, "x", 0, 0, 0, 0, equipo={"equipo": "PC"})
    from comun.db import conectar
    con = conectar()
    con.execute("UPDATE operaciones SET estado_desde = ? WHERE id = ?", ((HOY - timedelta(days=10)).isoformat(), op))
    con.commit()
    con.close()
    textos = [a["texto"] for a in avisos._avisos_astech(avisos._consultar(HOY))]
    assert "1 equipo hace más de 7 días sin avanzar en el taller" in textos
    db.actualizar_orden(op, "listo", "PC", None, None, None, 30, 0, 0)
    textos = [a["texto"] for a in avisos._avisos_astech(avisos._consultar(HOY))]
    assert "1 equipo listo para retirar" in textos


def test_aviso_de_meta_de_puntos():
    d = avisos._consultar(HOY)
    hoy = date(2026, 12, 10)
    textos = [(a["texto"], a["tono"]) for a in avisos._avisos_amway(dict(d, aw_meta_puntos=1000, aw_puntos_mes=100), hoy)]
    assert textos == [("Puntos del mes: 100 de 1.000 (10%)", "alerta")]
