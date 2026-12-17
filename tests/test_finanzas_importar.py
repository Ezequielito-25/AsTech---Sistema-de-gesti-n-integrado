"""Finanzas: rubros con límite e importación de movimientos del banco / Mercado Pago."""
import io
from datetime import date

import pandas as pd
import pytest

from finanzas import datos as d
from finanzas import importar as imp

HOY = date.today()


@pytest.fixture(autouse=True)
def rubros_iniciales():
    d.crear_tablas.__wrapped__()      # las pruebas vacían las tablas: vuelven los rubros de fábrica


@pytest.mark.parametrize("texto, numero", [
    ("$ -1.234,56", -1234.56), ("1,234.56", 1234.56), ("-1500.00", -1500.0), ("(500)", -500.0),
    ("1.234", 1234.0), ("12,5", 12.5), ("1.234.567", 1234567.0), ("", None), ("abc", None), (250, 250.0),
    ("1.234,56-", -1234.56)])
def test_importes(texto, numero):
    assert imp.a_numero(texto) == numero


@pytest.mark.parametrize("texto, fecha", [
    ("05/12/2026", date(2026, 12, 5)), ("5/12/26", date(2026, 12, 5)), ("2026-12-05T10:22:33.000-03:00",
                                                                        date(2026, 12, 5)),
    ("05-12-2026", date(2026, 12, 5)), ("Saldo anterior", None), ("", None)])
def test_fechas(texto, fecha):
    assert imp.a_fecha(texto) == fecha


BANCO = ("Banco de Ejemplo S.A.\nCuenta: CA $ 123-456/7\nPeríodo: 01/12/2026 al 15/12/2026\n\n"
         "Fecha;Descripción;Débito;Crédito;Saldo\n"
         "01/12/2026;COMPRA DEBITO CARREFOUR 4021;12.345,50;;100.000,00\n"
         "02/12/2026;TRANSFERENCIA RECIBIDA;;50.000,00;150.000,00\n"
         "03/12/2026;YPF SERVICENTRO;30.000,00;;120.000,00\n").encode("cp1252")

MERCADO_PAGO = ("RELEASE_DATE,TRANSACTION_TYPE,REFERENCE_ID,TRANSACTION_NET_AMOUNT,PARTIAL_BALANCE\n"
                "2026-12-04T09:00:00.000-03:00,Pago Rappi,111,-8500.00,10000.00\n"
                "2026-12-05T12:00:00.000-03:00,Dinero recibido,112,20000.00,30000.00\n"
                "2026-12-06T18:30:00.000-03:00,Pago Farmacity,113,-4200.50,25799.50\n").encode()


def test_archivo_del_banco_con_encabezado_y_debito_credito():
    df = imp.leer_tabla("movimientos.csv", BANCO)
    cols = imp.detectar_columnas(df)
    assert cols["fecha"] == "Fecha" and cols["concepto"] == "Descripción" and cols["debito"] == "Débito"
    movs = imp.movimientos(df, cols, imp.gastos_en_positivo(df, cols))
    assert [(m["fecha"].day, m["monto"]) for m in movs] == [(1, 12345.5), (3, 30000.0)]


def test_reporte_de_mercado_pago():
    df = imp.leer_tabla("account_statement.csv", MERCADO_PAGO)
    cols = imp.detectar_columnas(df)
    assert cols == {"fecha": "RELEASE_DATE", "concepto": "TRANSACTION_TYPE", "importe": "TRANSACTION_NET_AMOUNT",
                    "debito": None, "credito": None}
    assert imp.gastos_en_positivo(df, cols) is False
    movs = imp.movimientos(df, cols, False)
    assert [(m["concepto"], m["monto"]) for m in movs] == [("Pago Rappi", 8500.0), ("Pago Farmacity", 4200.5)]


def test_resumen_de_tarjeta_en_excel_con_gastos_en_positivo():
    salida = io.BytesIO()
    pd.DataFrame({"Fecha": [date(2026, 12, 1), date(2026, 12, 2), date(2026, 12, 3)],
                  "Establecimiento": ["NETFLIX.COM", "SU PAGO EN PESOS", "ZARA UNICENTER"],
                  "Importe": [7999.0, -150000.0, 45000.0]}).to_excel(salida, index=False)
    df = imp.leer_tabla("resumen.xlsx", salida.getvalue())
    cols = imp.detectar_columnas(df)
    assert imp.gastos_en_positivo(df, cols) is True
    assert [m["concepto"] for m in imp.movimientos(df, cols, True)] == ["NETFLIX.COM", "ZARA UNICENTER"]


def test_sugerir_rubro_por_palabras_y_por_lo_aprendido():
    rubros = {r["nombre"]: r["categoria"] for r in d.listar_rubros()}
    assert imp.sugerir("COMPRA DEBITO CARREFOUR 4021", {}, rubros) == ("Supermercado", "Necesidad")
    assert imp.sugerir("Pago Rappi", {}, rubros) == ("Comida afuera y delivery", "Deseo")
    assert imp.sugerir("Pago del diario", {}, rubros) == (None, "Necesidad")     # "dia" tiene que ser palabra entera
    reglas = {imp.clave_regla("KIOSCO EL TANO 123"): ("Salidas y ocio", "Deseo")}
    assert imp.sugerir("Kiosco El Tano 999", reglas, rubros) == ("Salidas y ocio", "Deseo")


def test_importar_carga_aprende_y_no_duplica():
    df = imp.leer_tabla("movimientos.csv", BANCO)
    cols = imp.detectar_columnas(df)
    movs = imp.movimientos(df, cols, True)
    rubros = {r["nombre"]: r["categoria"] for r in d.listar_rubros()}
    tabla = imp.preparar(movs, {}, rubros, d.gastos_existentes(date(2026, 12, 1), date(2026, 12, 31)))
    assert list(tabla["rubro"]) == ["Supermercado", "Combustible y transporte"] and tabla["importar"].all()
    tabla.loc[1, "rubro"] = "Otros"                               # lo corrijo a mano
    n, meses = imp.importar(tabla)
    assert n == 2 and meses == [(2026, 12)]
    gastos = d.listar_gastos_df(2026, 12)
    assert list(gastos["rubro"]) == ["Supermercado", "Otros"] and gastos["monto"].sum() == 42345.5
    # La segunda vez: ya estaban, y recuerda la corrección
    reglas = {r["clave"]: (r["rubro"], r["categoria"]) for r in d.listar_reglas()}
    tabla = imp.preparar(movs, reglas, rubros, d.gastos_existentes(date(2026, 12, 1), date(2026, 12, 31)))
    assert not tabla["importar"].any() and set(tabla["nota"]) == {"Ya estaba cargado"}
    assert tabla.loc[1, "rubro"] == "Otros"


def test_rubros_limites_y_aviso(monkeypatch):
    from comun import avisos
    rubros = pd.DataFrame(d.listar_rubros())
    rubros.loc[rubros["nombre"] == "Comida afuera y delivery", "limite"] = 10000
    d.guardar_rubros(rubros)
    d.reemplazar_tabla("ingresos", HOY.year, HOY.month, pd.DataFrame([{"concepto": "Sueldo", "dia": 1,
                                                                       "monto": 1_000_000}]))
    gastos = pd.DataFrame([{"fecha": HOY.replace(day=1), "concepto": "Pizza", "rubro": "Comida afuera y delivery",
                            "categoria": None, "monto": 8500}])
    d.reemplazar_gastos(HOY.year, HOY.month, gastos)
    g = d.listar_gastos_df(HOY.year, HOY.month)
    assert g.loc[0, "categoria"] == "Deseo"                       # tomó la categoría del rubro
    fila = next(r for r in d.gastado_por_rubro(HOY.year, HOY.month) if r["nombre"] == "Comida afuera y delivery")
    assert fila["gastado"] == 8500 and fila["limite"] == 10000
    textos = [a["texto"] for a in avisos.calcular(HOY)["finanzas"]]
    assert any("Comida afuera y delivery: ya usaste el 85%" in t for t in textos), textos
    # Borrar un rubro deja sus gastos sin rubro
    d.guardar_rubros(rubros[rubros["nombre"] != "Comida afuera y delivery"])
    assert d.listar_gastos_df(HOY.year, HOY.month).loc[0, "rubro"] is None


def test_pantalla_dia_a_dia():
    from tests.ayuda import correr_pantalla
    at = correr_pantalla("from finanzas import pantalla\npantalla.render()", {"fin_pestana": "💸 Día a día"})
    assert not at.exception
    assert any("Límites por rubro" in s.value for s in at.subheader)
