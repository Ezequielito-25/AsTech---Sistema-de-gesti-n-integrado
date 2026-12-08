"""Reporte mensual de AsTech en PDF: ventas y reparaciones, cobros por medio de pago, caja, taller,
productos más vendidos, stock por agotarse y quién debe."""
import calendar

from astech import datos as db
from comun.db import conectar
from comun.formato import dolares, pesos
from comun.reporte_pdf import documento, seccion

MESES = ["Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio", "Agosto", "Septiembre", "Octubre",
         "Noviembre", "Diciembre"]


def _rango(anio, mes):
    return f"{anio}-{mes:02d}-01", f"{anio}-{mes:02d}-{calendar.monthrange(anio, mes)[1]:02d}"


def datos_mes(anio, mes):
    desde, hasta = _rango(anio, mes)
    con = conectar()
    try:
        def uno(sql, *p):
            return dict(con.execute(sql, (desde, hasta, *p)).fetchone())

        def varios(sql, *p):
            return [dict(f) for f in con.execute(sql, (desde, hasta, *p)).fetchall()]

        ops = uno("""SELECT COUNT(*) FILTER (WHERE tipo = 'venta') AS ventas,
                            COUNT(*) FILTER (WHERE tipo = 'reparacion') AS reparaciones,
                            COUNT(DISTINCT cliente_id) AS clientes,
                            COALESCE(SUM(monto_ars), 0) AS facturado_ars, COALESCE(SUM(monto_usd), 0) AS facturado_usd,
                            COALESCE(SUM(monto_ars) FILTER (WHERE tipo = 'venta'), 0) AS ventas_ars,
                            COALESCE(SUM(monto_ars) FILTER (WHERE tipo = 'reparacion'), 0) AS reparaciones_ars
                     FROM operaciones WHERE fecha BETWEEN ? AND ?""")
        cobros = varios("""SELECT medio, COUNT(*) AS n, SUM(ars) AS ars, SUM(usd) AS usd FROM pagos
                           WHERE fecha BETWEEN ? AND ? GROUP BY medio ORDER BY SUM(ars) DESC""")
        movimientos = varios("""SELECT tipo, SUM(ars) AS ars, SUM(usd) AS usd FROM caja_movimientos
                                WHERE fecha BETWEEN ? AND ? GROUP BY tipo""")
        taller = uno("""SELECT COUNT(*) FILTER (WHERE fecha BETWEEN ? AND ?) AS ingresaron,
                               COUNT(*) FILTER (WHERE fecha_entrega BETWEEN ? AND ?) AS entregados
                        FROM operaciones WHERE tipo = 'reparacion' AND estado IS NOT NULL
                          AND (fecha BETWEEN ? AND ? OR fecha_entrega BETWEEN ? AND ?)""",
                     *([desde, hasta] * 3))
        top = varios("""SELECT i.descripcion, SUM(i.cantidad) AS unidades, SUM(i.precio_ars * i.cantidad) AS ars,
                               SUM(i.precio_usd * i.cantidad) AS usd
                        FROM operacion_items i JOIN operaciones o ON o.id = i.operacion_id
                        WHERE o.fecha BETWEEN ? AND ?
                        GROUP BY i.descripcion ORDER BY SUM(i.cantidad) DESC, SUM(i.precio_ars * i.cantidad) DESC
                        LIMIT 10""")
    finally:
        con.close()
    en_taller = db.ordenes_en_taller()
    return {"ops": ops, "cobros": cobros, "movimientos": movimientos, "taller": taller, "top": top,
            "en_taller": en_taller, "bajo_stock": [p for p in db.listar_productos() if db.bajo_stock(p)],
            "deudores": db.clientes_deudores()}


def _plata(ars, usd):
    partes = [pesos(ars or 0)]
    if (usd or 0) > 0.005:
        partes.append(dolares(usd))
    return " + ".join(partes)


def generar(anio, mes):
    d = datos_mes(anio, mes)
    o = d["ops"]
    secciones = [seccion("Resumen", [
        ["Concepto", "Valor"],
        ["Ventas", o["ventas"]],
        ["Reparaciones", o["reparaciones"]],
        ["Clientes atendidos", o["clientes"]],
        ["Facturado", _plata(o["facturado_ars"], o["facturado_usd"])],
        ["Facturado en ventas", pesos(o["ventas_ars"])],
        ["Facturado en reparaciones", pesos(o["reparaciones_ars"])],
    ], [3, 2])]

    filas = [["Medio de pago", "Cobros", "Pesos", "Dólares"]]
    filas += [[db.MEDIOS.get(c["medio"], c["medio"]).split(" ", 1)[-1], c["n"], pesos(c["ars"]), dolares(c["usd"])]
              for c in d["cobros"]]
    if len(filas) > 1:
        filas.append(["Total", sum(c["n"] for c in d["cobros"]), pesos(sum(c["ars"] for c in d["cobros"])),
                      dolares(sum(c["usd"] for c in d["cobros"]))])
    secciones.append(seccion("Cobrado en el mes", filas, [2, 1, 1.5, 1.5],
                             nota="Incluye cobros de deudas de meses anteriores. Cuenta desde que existe la caja."))

    if d["movimientos"]:
        secciones.append(seccion("Movimientos de caja", [["Movimiento", "Pesos", "Dólares"]] + [
            [db.MOVIMIENTOS_CAJA[m["tipo"]][0].split(" ", 1)[-1], pesos(m["ars"]), dolares(m["usd"])]
            for m in d["movimientos"]], [2, 1.5, 1.5]))

    t = d["taller"]
    texto = (f"Ingresaron {t['ingresaron']} equipos y se entregaron {t['entregados']}. "
             f"Hoy hay {len(d['en_taller'])} en el taller.")
    filas = [["N°", "Cliente", "Equipo", "Estado", "Días"]] + [
        [x["id"], x["cliente"], x["equipo"] or "", db.ESTADOS[x["estado"]][0], db.dias_en_estado(x)]
        for x in d["en_taller"]]
    secciones.append(seccion("Taller", filas if d["en_taller"] else None, [0.6, 2.2, 2.4, 1.8, 0.6], texto=texto))

    secciones.append(seccion("Productos más vendidos", [["Producto", "Unidades", "Pesos", "Dólares"]] + [
        [p["descripcion"], p["unidades"], pesos(p["ars"]), dolares(p["usd"])] for p in d["top"]], [3.4, 1, 1.4, 1.2]))

    if d["bajo_stock"]:
        secciones.append(seccion("Por agotarse (hoy)", [["Producto", "Stock", "Mínimo"]] + [
            [p["descripcion"], p["stock"], p["stock_minimo"]] for p in d["bajo_stock"]], [4, 1, 1]))

    deu = d["deudores"]
    if not deu.empty:
        secciones.append(seccion("Quién debe (hoy, todas las fechas)", [["Cliente", "Operaciones", "Pesos", "Dólares"]] + [
            [r.cliente, r.operaciones_pendientes, pesos(r.deuda_ars), dolares(r.deuda_usd)] for r in deu.itertuples()],
            [3, 1, 1.5, 1.5]))

    return documento("Reporte mensual", f"{MESES[mes - 1]} {anio}", secciones, "astech",
                     "AsTech — Tienda Informática y Servicio Técnico")
