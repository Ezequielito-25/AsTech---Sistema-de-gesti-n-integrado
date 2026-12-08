"""Finanzas personales: gastos fijos con check de pagado, copiar mes, cuotas, metas y estados."""
from datetime import date

import pandas as pd

from finanzas import datos as d
from finanzas.pantalla import _estado


def _fijos(filas):
    return pd.DataFrame(filas, columns=["concepto", "vence_dia", "monto", "pagado", "cuota_id"])


def test_guardar_y_leer_fijos_con_pagado():
    d.reemplazar_tabla("fijos", 2026, 11, _fijos([["Luz", 10, 5000, True, None], ["Gas", None, 3000, None, None],
                                                 [None, None, None, None, None]]))
    df = d.listar_df("fijos", 2026, 11)
    assert df["concepto"].tolist() == ["Luz", "Gas"]          # el renglón vacío no se guarda
    assert df["pagado"].tolist() == [True, False]             # vacío = sin pagar
    assert df["pagado"].dtype == bool


def test_copiar_mes_anterior_arranca_sin_pagar_y_no_copia_cuotas():
    d.reemplazar_tabla("fijos", 2026, 11, _fijos([["Luz", 10, 5000, True, None]]))
    d.agregar_compra_en_cuotas("Heladera", 30000, 3, 2026, 12, 15)
    d.copiar_recurrentes(2026, 12)
    df = d.listar_df("fijos", 2026, 12)
    assert sorted(df["concepto"]) == ["Heladera (cuota 1/3)", "Luz"]
    assert not df["pagado"].any()
    d.copiar_recurrentes(2026, 12)                            # segunda vez no duplica
    assert len(d.listar_df("fijos", 2026, 12)) == 2


def test_cuotas_se_reparten_en_los_meses_y_cruzan_el_anio():
    cid = d.agregar_compra_en_cuotas("TV", 25000, 3, 2026, 11, 10)
    assert d.listar_df("fijos", 2026, 11)["concepto"].tolist() == ["TV (cuota 1/3)"]
    assert d.listar_df("fijos", 2027, 1)["concepto"].tolist() == ["TV (cuota 3/3)"]
    compra = d.listar_compras_en_cuotas()[0]
    assert (compra["cuotas_sin_pagar"], compra["resta"]) == (3, 75000)
    assert divmod(compra["ultima"] - 1, 12) == (2027, 0)      # termina en enero 2027


def test_guardar_mes_conserva_la_cuota_y_eliminar_deja_las_pagadas():
    cid = d.agregar_compra_en_cuotas("TV", 25000, 2, 2026, 11, 10)
    df = d.listar_df("fijos", 2026, 11)
    df["pagado"] = True
    d.reemplazar_tabla("fijos", 2026, 11, df)                 # como el botón Guardar mes
    assert d.listar_compras_en_cuotas()[0]["cuotas_sin_pagar"] == 1
    d.eliminar_compra_en_cuotas(cid)
    assert d.listar_df("fijos", 2026, 11)["concepto"].tolist() == ["TV (cuota 1/2)"]   # la pagada queda
    assert d.listar_df("fijos", 2026, 12).empty
    assert d.listar_compras_en_cuotas() == []


def test_metas_de_ahorro():
    d.agregar_meta("Vacaciones", 1_200_000, date(2027, 3, 1), 200_000)
    meta = d.listar_metas()[0]
    assert d.por_mes_para_meta(meta, date(2026, 12, 7)) == (1_000_000 / 3, 3)
    d.sumar_a_meta(meta["id"], -5_000_000)
    assert d.listar_metas()[0]["ahorrado"] == 0               # nunca negativo
    d.sumar_a_meta(meta["id"], 1_300_000)
    assert d.por_mes_para_meta(d.listar_metas()[0]) is None   # meta cumplida


def test_resumen_del_mes():
    d.reemplazar_tabla("ingresos", 2026, 12, pd.DataFrame({"concepto": ["Sueldo"], "dia": [1], "monto": [1_000_000]}))
    d.reemplazar_tabla("fijos", 2026, 12, _fijos([["Alquiler", 5, 300_000, False, None]]))
    r = d.resumen_mes(2026, 12)
    assert r["ahorro"] == 150_000                             # 15% por defecto
    assert r["libre"] == 1_000_000 - 150_000 - 300_000


def test_estado_de_cada_gasto():
    hoy = date(2026, 12, 10)
    assert _estado(True, 5, 2026, 12, hoy) == ("pagado", "✅ Pagado")
    assert _estado(False, 5, 2026, 12, hoy) == ("vencido", "🔴 Vencido")
    assert _estado(False, 10, 2026, 12, hoy) == ("proximo", "⚠️ Vence hoy")
    assert _estado(False, 11, 2026, 12, hoy) == ("proximo", "⚠️ Vence mañana")
    assert _estado(False, 13, 2026, 12, hoy) == ("proximo", "⚠️ Vence en 3 días")
    assert _estado(False, 20, 2026, 12, hoy)[0] == "pendiente"
    assert _estado(False, None, 2026, 12, hoy)[0] == "pendiente"
    assert _estado(False, 20, 2026, 11, hoy) == ("pendiente", "Sin marcar")    # meses pasados sin color
    assert _estado(False, 1, 2027, 1, hoy)[0] == "pendiente"
