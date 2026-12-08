"""Reporte mensual de Amway en PDF: ventas y puntos (con la meta), pedidos y ganancias, productos más
vendidos, altas de asociados y quién debe."""
import calendar
from datetime import date

from amway import datos as adb
from amway import datos_pedidos as dp
from comun.db import conectar
from comun.formato import fecha, numero, pesos
from comun.reporte_pdf import documento, seccion

MESES = ["Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio", "Agosto", "Septiembre", "Octubre",
         "Noviembre", "Diciembre"]


def datos_mes(anio, mes):
    desde, hasta = f"{anio}-{mes:02d}-01", f"{anio}-{mes:02d}-{calendar.monthrange(anio, mes)[1]:02d}"
    con = conectar()
    try:
        pedidos = dict(con.execute("""
            SELECT COUNT(DISTINCT p.id) AS pedidos, COUNT(DISTINCT p.id) FILTER (WHERE NOT p.pagado) AS sin_pagar,
                   COUNT(DISTINCT p.id) FILTER (WHERE NOT p.entregado) AS sin_entregar
            FROM amway_pedidos p WHERE p.fecha BETWEEN ? AND ?""", (desde, hasta)).fetchone())
        altas = con.execute("SELECT COUNT(*) AS n FROM amway_asociados WHERE fecha_alta BETWEEN ? AND ?",
                            (desde, hasta)).fetchone()["n"]
    finally:
        con.close()
    return {"clientes": adb.totales("cliente", anio, mes), "asociados": adb.totales("asociado", anio, mes),
            "meta": adb.meta_puntos(anio, mes), "pedidos": pedidos, "altas": altas,
            "ganancias": dp.ganancias(anio, mes), "deudores": dp.deudores()}


def generar(anio, mes, hoy=None):
    d = datos_mes(anio, mes)
    c, a = d["clientes"], d["asociados"]
    puntos = c["puntos"] + a["puntos"]
    filas = [["Concepto", "Clientes", "Asociados", "Total"],
             ["Compras registradas", c["filas"], a["filas"], c["filas"] + a["filas"]],
             ["Ventas", pesos(c["ventas"]), pesos(a["ventas"]), pesos(c["ventas"] + a["ventas"])],
             ["Puntos", numero(c["puntos"], 1), numero(a["puntos"], 1), numero(puntos, 1)]]
    texto = None
    if d["meta"]:
        ratio, faltan, *_ = adb.ritmo_meta(puntos, d["meta"], hoy or date.today(), anio, mes)
        texto = (f"Meta de puntos: {numero(d['meta'])}. Llegaste al {ratio:.0%}"
                 + ("" if faltan <= 0 else f" (faltaron {numero(faltan)})") + ".")
    secciones = [seccion("Ventas y puntos", filas, [2, 1.3, 1.3, 1.3], texto=texto)]

    p = d["pedidos"]
    g = d["ganancias"]
    vendido = sum(x["vendido"] or 0 for x in g)
    ganancia = sum(x["ganancia"] or 0 for x in g)
    secciones.append(seccion("Pedidos", [
        ["Concepto", "Valor"],
        ["Pedidos del mes", p["pedidos"]],
        ["Sin pagar", p["sin_pagar"]],
        ["Sin entregar", p["sin_entregar"]],
        ["Vendido en pedidos", pesos(vendido)],
        ["Ganancia", pesos(ganancia)],
        ["Altas de asociados", d["altas"]],
    ], [3, 2], nota="La ganancia solo cuenta productos con precio empresario cargado." if any(
        x["falta_costo"] for x in g) else None))

    secciones.append(seccion("Productos más vendidos", [["Producto", "Unidades", "Vendido", "Ganancia", "Puntos"]] + [
        [x["producto"], x["cantidad"], pesos(x["vendido"]), pesos(x["ganancia"]) if x["ganancia"] is not None else "—",
         numero(x["puntos"] or 0, 1)]
        for x in sorted(g, key=lambda x: -(x["cantidad"] or 0))[:10]], [3.4, 0.9, 1.3, 1.3, 0.9]))

    if d["deudores"]:
        secciones.append(seccion("Quién debe (hoy, todas las fechas)", [["Persona", "Pedidos", "Debe", "Desde"]] + [
            [x["nombre"], x["pedidos"], pesos(x["debe"]), fecha(x["desde"])] for x in d["deudores"]],
            [3, 1, 1.5, 1.5]))

    return documento("Reporte mensual", f"{MESES[mes - 1]} {anio}", secciones, "amway", "Amway — Ventas y equipo")
