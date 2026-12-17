"""Datos de pedidos, stock, fichas de clientes y ganancias de Amway.

Cómo funciona el stock:
- Cada entrada o salida es un movimiento (compra a Amway, venta, o ajuste por conteo).
  El stock de un producto es la suma de sus movimientos: así siempre se sabe de dónde salió cada número.
- Al registrar un pedido se descuenta lo que hay en stock. Lo que falta queda "a comprar".
- Al registrar una compra a Amway, el stock sube y se completan solos los pedidos que esperaban
  ese producto, empezando por los más viejos.

Ganancia de cada producto vendido = (precio de venta - precio empresario) x cantidad.
El precio empresario se guarda en el pedido, así la ganancia no cambia si después cambian los precios.
"""
import math
from datetime import date, datetime

from amway.datos import _txt
from comun.db import conectar, digitos, normalizar


def _ahora():
    return datetime.now().isoformat(timespec="seconds")


def _iso(fecha):
    return fecha.isoformat() if isinstance(fecha, date) else str(fecha)


def _costo(precio_empresario):
    """El precio empresario guardado como 0 o vacío significa 'no cargado'."""
    return float(precio_empresario) if precio_empresario else None


# ---------------------------------------------------------------- CATÁLOGO CON STOCK
def catalogo_con_stock():
    """Todos los productos con precios, puntos, stock actual y unidades que faltan comprar para pedidos."""
    con = conectar()
    filas = con.execute("""
        SELECT p.id, p.nombre, p.categoria, p.precio_cliente, p.precio_empresario,
               COALESCE(p.puntos, 0) AS puntos,
               COALESCE(m.stock, 0) AS stock, COALESCE(f.a_comprar, 0) AS a_comprar
        FROM amway_productos p
        LEFT JOIN (SELECT producto_id, SUM(cantidad) AS stock
                   FROM amway_movimientos GROUP BY producto_id) m ON m.producto_id = p.id
        LEFT JOIN (SELECT producto_id, SUM(a_comprar) AS a_comprar
                   FROM amway_pedido_items WHERE a_comprar > 0 GROUP BY producto_id) f ON f.producto_id = p.id
        ORDER BY lower(p.nombre)
    """).fetchall()
    con.close()
    return [dict(f) for f in filas]


def actualizar_precios(filas):
    """filas: lista de (id, precio_cliente, precio_empresario, puntos). Se guardan todas juntas."""
    con = conectar()
    con.executemany(
        "UPDATE amway_productos SET precio_cliente = ?, precio_empresario = ?, puntos = ? WHERE id = ?",
        [(pc, pe, pts, pid) for pid, pc, pe, pts in filas],
    )
    con.commit()
    con.close()


def _stock_de(con, producto_ids):
    if not producto_ids:
        return {}
    filas = con.execute(
        "SELECT producto_id, SUM(cantidad) AS stock FROM amway_movimientos "
        "WHERE producto_id = ANY(?) GROUP BY producto_id",
        (list(producto_ids),),
    ).fetchall()
    stock = {pid: 0 for pid in producto_ids}
    stock.update({f["producto_id"]: int(f["stock"]) for f in filas})
    return stock


def _asignar_pendientes(con, producto_ids, fecha):
    """Usa el stock disponible para completar pedidos que esperaban esos productos (los más viejos primero).
    Devuelve los ids de pedidos que recibieron unidades."""
    stock = _stock_de(con, producto_ids)
    tocados = set()
    for pid in producto_ids:
        disponible = stock.get(pid, 0)
        if disponible <= 0:
            continue
        pendientes = con.execute(
            """SELECT i.id, i.pedido_id, i.a_comprar FROM amway_pedido_items i
               JOIN amway_pedidos p ON p.id = i.pedido_id
               WHERE i.producto_id = ? AND i.a_comprar > 0 ORDER BY p.fecha, p.id, i.id""",
            (pid,),
        ).fetchall()
        for it in pendientes:
            if disponible <= 0:
                break
            asignar = min(it["a_comprar"], disponible)
            con.execute("UPDATE amway_pedido_items SET a_comprar = a_comprar - ? WHERE id = ?", (asignar, it["id"]))
            con.execute(
                "INSERT INTO amway_movimientos (producto_id, fecha, tipo, cantidad, pedido_id, nota, creado) "
                "VALUES (?, ?, 'venta', ?, ?, 'Pedido completado con stock nuevo', ?)",
                (pid, _iso(fecha), -asignar, it["pedido_id"], _ahora()),
            )
            disponible -= asignar
            tocados.add(it["pedido_id"])
    return tocados


def _pedidos_completos(con, pedido_ids):
    """De esos pedidos, cuáles ya no tienen nada por comprar: [(id, nombre)]."""
    if not pedido_ids:
        return []
    filas = con.execute(
        """SELECT p.id, p.nombre FROM amway_pedidos p
           WHERE p.id = ANY(?) AND NOT EXISTS
                 (SELECT 1 FROM amway_pedido_items i WHERE i.pedido_id = p.id AND i.a_comprar > 0)
           ORDER BY p.id""",
        (list(pedido_ids),),
    ).fetchall()
    return [(f["id"], f["nombre"]) for f in filas]


# ---------------------------------------------------------------- COMPRAS A AMWAY Y CONTEO
def registrar_compra(fecha, lineas, nota=None):
    """Compra a Amway. lineas: [{producto_id, cantidad, costo}]. Suma al stock y completa pedidos pendientes.
    Devuelve [(pedido_id, nombre)] de los pedidos que quedaron completos."""
    lineas = [l for l in lineas if l.get("producto_id") and int(l.get("cantidad") or 0) > 0]
    if not lineas:
        return []
    con = conectar()
    con.executemany(
        "INSERT INTO amway_movimientos (producto_id, fecha, tipo, cantidad, costo, nota, creado) "
        "VALUES (?, ?, 'compra', ?, ?, ?, ?)",
        [(l["producto_id"], _iso(fecha), int(l["cantidad"]), l.get("costo"), _txt(nota), _ahora()) for l in lineas],
    )
    tocados = _asignar_pendientes(con, sorted({l["producto_id"] for l in lineas}), fecha)
    completos = _pedidos_completos(con, tocados)
    con.commit()
    con.close()
    return completos


def ajustar_stock(nuevos, fecha=None):
    """Corrige el stock según un conteo. nuevos: {producto_id: unidades que hay realmente}.
    Guarda la diferencia como 'ajuste'. Si sube, completa pedidos pendientes. Devuelve pedidos completados."""
    fecha = fecha or date.today()
    con = conectar()
    actual = _stock_de(con, list(nuevos))
    cambios = [(pid, int(n) - actual.get(pid, 0)) for pid, n in nuevos.items() if int(n) != actual.get(pid, 0)]
    con.executemany(
        "INSERT INTO amway_movimientos (producto_id, fecha, tipo, cantidad, nota, creado) "
        "VALUES (?, ?, 'ajuste', ?, 'Corrección por conteo', ?)",
        [(pid, _iso(fecha), dif, _ahora()) for pid, dif in cambios],
    )
    subieron = sorted(pid for pid, dif in cambios if dif > 0)
    completos = _pedidos_completos(con, _asignar_pendientes(con, subieron, fecha))
    con.commit()
    con.close()
    return len(cambios), completos


def lista_para_comprar():
    """Lo que falta comprar a Amway para cumplir pedidos, con para quién es cada cosa."""
    con = conectar()
    filas = con.execute("""
        SELECT i.producto_id, i.producto, SUM(i.a_comprar) AS cantidad,
               STRING_AGG(DISTINCT p.nombre, ', ') AS para,
               MAX(pr.precio_empresario) AS costo
        FROM amway_pedido_items i
        JOIN amway_pedidos p ON p.id = i.pedido_id
        LEFT JOIN amway_productos pr ON pr.id = i.producto_id
        WHERE i.a_comprar > 0
        GROUP BY i.producto_id, i.producto
        ORDER BY lower(i.producto)
    """).fetchall()
    con.close()
    return [dict(f) for f in filas]


def pedido_sugerido(hoy=None, cobertura_dias=30, historia_dias=90):
    """Qué pedirle a Amway: lo que falta para los pedidos de tus clientes + lo que conviene reponer para que el
    stock te alcance `cobertura_dias`, según lo que vendiste en los últimos `historia_dias`.
    [{producto_id, producto, vendidas, por_mes, stock, para_pedidos, reponer, sugerido, costo, puntos}],
    lo más urgente primero. Solo productos con ventas o con pedidos esperando."""
    hoy = hoy or date.today()
    desde = date.fromordinal(hoy.toordinal() - historia_dias).isoformat()
    con = conectar()
    filas = con.execute("""
        SELECT p.id AS producto_id, p.nombre AS producto, p.precio_empresario AS costo,
               COALESCE(p.puntos, 0) AS puntos,
               COALESCE(v.vendidas, 0) AS vendidas, COALESCE(m.stock, 0) AS stock,
               COALESCE(f.a_comprar, 0) AS para_pedidos
        FROM amway_productos p
        LEFT JOIN (SELECT producto_id, -SUM(cantidad) AS vendidas FROM amway_movimientos
                   WHERE tipo = 'venta' AND fecha >= ? GROUP BY producto_id) v ON v.producto_id = p.id
        LEFT JOIN (SELECT producto_id, SUM(cantidad) AS stock FROM amway_movimientos GROUP BY producto_id) m
               ON m.producto_id = p.id
        LEFT JOIN (SELECT producto_id, SUM(a_comprar) AS a_comprar FROM amway_pedido_items
                   WHERE a_comprar > 0 GROUP BY producto_id) f ON f.producto_id = p.id
        WHERE COALESCE(v.vendidas, 0) > 0 OR COALESCE(f.a_comprar, 0) > 0
    """, (desde,)).fetchall()
    con.close()
    resultado = []
    for f in filas:
        por_mes = float(f["vendidas"]) * 30 / historia_dias
        necesita = math.ceil(por_mes * cobertura_dias / 30 - 1e-9)
        reponer = max(0, necesita - max(int(f["stock"]), 0))
        sugerido = int(f["para_pedidos"]) + reponer
        if sugerido <= 0:
            continue
        resultado.append({**dict(f), "por_mes": round(por_mes, 1), "reponer": reponer, "sugerido": sugerido,
                          "costo": _costo(f["costo"]), "stock": int(f["stock"]), "vendidas": int(f["vendidas"]),
                          "para_pedidos": int(f["para_pedidos"])})
    return sorted(resultado, key=lambda r: (-r["para_pedidos"], -(r["reponer"] / max(r["por_mes"], 0.1)),
                                            r["producto"].lower()))


# ---------------------------------------------------------------- PEDIDOS
def registrar_pedido(fecha, persona_tipo, persona_id, nombre, telefono, direccion, lineas,
                     pagado=False, entregado=False, notas=None):
    """Registra un pedido. lineas: [{producto_id, producto, cantidad, precio, costo, puntos}] (precio y puntos
    por unidad). Descuenta del stock lo que hay; lo demás queda 'a comprar'. También lo anota en la tabla
    de ventas del mes. Devuelve (pedido_id, faltantes) con faltantes = [(producto, unidades)]."""
    con = conectar()
    stock = _stock_de(con, sorted({l["producto_id"] for l in lineas if l.get("producto_id")}))
    pedido_id = con.execute(
        """INSERT INTO amway_pedidos (fecha, persona_tipo, persona_id, nombre, telefono, direccion,
           pagado, entregado, notas, creado) VALUES (?,?,?,?,?,?,?,?,?,?) RETURNING id""",
        (_iso(fecha), persona_tipo, persona_id, nombre.strip(), _txt(telefono), _txt(direccion),
         bool(pagado), bool(entregado), _txt(notas), _ahora()),
    ).fetchone()["id"]

    items, movimientos, faltantes = [], [], []
    for l in lineas:
        cant = int(l["cantidad"])
        pid = l.get("producto_id")
        de_stock = min(cant, max(stock.get(pid, 0), 0)) if pid else 0
        if pid:
            stock[pid] = stock.get(pid, 0) - de_stock
        a_comprar = cant - de_stock
        items.append((pedido_id, pid, l["producto"], cant, float(l["precio"] or 0), l.get("costo"),
                      float(l.get("puntos") or 0), a_comprar))
        if de_stock:
            movimientos.append((pid, _iso(fecha), -de_stock, pedido_id, _ahora()))
        if a_comprar:
            faltantes.append((l["producto"], a_comprar))
    con.executemany(
        """INSERT INTO amway_pedido_items (pedido_id, producto_id, producto, cantidad, precio, costo, puntos,
           a_comprar) VALUES (?,?,?,?,?,?,?,?)""", items)
    con.executemany(
        "INSERT INTO amway_movimientos (producto_id, fecha, tipo, cantidad, pedido_id, creado) "
        "VALUES (?, ?, 'venta', ?, ?, ?)", movimientos)

    # La venta también aparece en la tabla del mes (clientes o asociados)
    tipo_registro = "asociado" if persona_tipo == "asociado" else "cliente"
    f = fecha if isinstance(fecha, date) else date.fromisoformat(str(fecha)[:10])
    con.executemany(
        """INSERT INTO amway_registros (tipo, anio, mes, numero, nombre, telefono, direccion, fecha,
           descripcion, cantidad, valor, puntos, pedido_id) VALUES (?,?,?,NULL,?,?,?,?,?,?,?,?,?)""",
        [(tipo_registro, f.year, f.month, nombre.strip(), _txt(telefono), _txt(direccion), f.isoformat(),
          it[2], it[3], it[4] * it[3], it[6] * it[3], pedido_id) for it in items],
    )
    con.commit()
    con.close()
    return pedido_id, faltantes


def listar_pedidos(limite=300):
    """Pedidos más recientes primero, con total, puntos, ganancia y unidades que faltan comprar."""
    con = conectar()
    filas = con.execute("""
        SELECT p.id, p.fecha, p.persona_tipo, p.persona_id, p.nombre, p.telefono, p.direccion,
               p.pagado, p.entregado, p.notas,
               COALESCE(SUM(i.precio * i.cantidad), 0) AS total,
               COALESCE(SUM(i.puntos * i.cantidad), 0) AS puntos,
               COALESCE(SUM(i.a_comprar), 0) AS a_comprar,
               COALESCE(SUM(CASE WHEN i.costo IS NOT NULL THEN (i.precio - i.costo) * i.cantidad END), 0) AS ganancia,
               COALESCE(BOOL_OR(i.costo IS NULL), FALSE) AS falta_costo
        FROM amway_pedidos p LEFT JOIN amway_pedido_items i ON i.pedido_id = p.id
        GROUP BY p.id
        ORDER BY p.fecha DESC, p.id DESC
        LIMIT ?
    """, (limite,)).fetchall()
    con.close()
    return [dict(f) for f in filas]


def items_de_pedidos(pedido_ids):
    """{pedido_id: [items]} para varios pedidos en una sola consulta."""
    if not pedido_ids:
        return {}
    con = conectar()
    filas = con.execute(
        "SELECT * FROM amway_pedido_items WHERE pedido_id = ANY(?) ORDER BY pedido_id, id",
        (list(pedido_ids),),
    ).fetchall()
    con.close()
    items = {}
    for f in filas:
        items.setdefault(f["pedido_id"], []).append(dict(f))
    return items


def marcar_pedido(pedido_id, campo, valor):
    """Marca un pedido como pagado o entregado (o lo desmarca)."""
    if campo not in ("pagado", "entregado"):
        raise ValueError(campo)
    con = conectar()
    con.execute(f"UPDATE amway_pedidos SET {campo} = ? WHERE id = ?", (bool(valor), pedido_id))
    con.commit()
    con.close()


def eliminar_pedido(pedido_id):
    """Borra el pedido: lo que se había descontado vuelve al stock (y puede completar otros pedidos que
    esperaban esos productos) y se quita de la tabla del mes. Devuelve pedidos que quedaron completos."""
    con = conectar()
    productos = [f["producto_id"] for f in con.execute(
        "SELECT DISTINCT producto_id FROM amway_movimientos WHERE pedido_id = ? AND tipo = 'venta'",
        (pedido_id,)).fetchall()]
    con.execute("DELETE FROM amway_movimientos WHERE pedido_id = ? AND tipo = 'venta'", (pedido_id,))
    con.execute("DELETE FROM amway_registros WHERE pedido_id = ?", (pedido_id,))
    con.execute("DELETE FROM amway_pedidos WHERE id = ?", (pedido_id,))
    completos = _pedidos_completos(con, _asignar_pendientes(con, productos, date.today()))
    con.commit()
    con.close()
    return completos


def deudores():
    """Pedidos sin pagar agrupados por persona: cuánto debe cada uno y desde cuándo."""
    con = conectar()
    filas = con.execute("""
        SELECT p.nombre, MAX(p.telefono) AS telefono, COUNT(DISTINCT p.id) AS pedidos,
               SUM(i.precio * i.cantidad) AS debe, MIN(p.fecha) AS desde
        FROM amway_pedidos p JOIN amway_pedido_items i ON i.pedido_id = p.id
        WHERE NOT p.pagado
        GROUP BY p.persona_tipo, COALESCE(p.persona_id::TEXT, p.nombre), p.nombre
        ORDER BY debe DESC
    """).fetchall()
    con.close()
    return [dict(f) for f in filas]


def ganancias(anio, mes=None):
    """Ventas, costo y ganancia por producto en un mes (o en todo el año si mes es None)."""
    desde = f"{anio}-{mes:02d}-01" if mes else f"{anio}-01-01"
    hasta = f"{anio}-{mes:02d}-31" if mes else f"{anio}-12-31"
    con = conectar()
    filas = con.execute("""
        SELECT i.producto,
               SUM(i.cantidad) AS cantidad,
               SUM(i.precio * i.cantidad) AS vendido,
               SUM(CASE WHEN i.costo IS NOT NULL THEN i.costo * i.cantidad END) AS costo,
               SUM(CASE WHEN i.costo IS NOT NULL THEN (i.precio - i.costo) * i.cantidad END) AS ganancia,
               SUM(i.puntos * i.cantidad) AS puntos,
               BOOL_OR(i.costo IS NULL) AS falta_costo
        FROM amway_pedido_items i JOIN amway_pedidos p ON p.id = i.pedido_id
        WHERE p.fecha BETWEEN ? AND ?
        GROUP BY i.producto
        ORDER BY ganancia DESC NULLS LAST, vendido DESC
    """, (desde, hasta)).fetchall()
    con.close()
    return [dict(f) for f in filas]


# ---------------------------------------------------------------- FICHAS DE CLIENTES
def agregar_cliente(nombre, telefono=None, direccion=None, email=None, notas=None):
    con = conectar()
    nuevo = con.execute(
        "INSERT INTO amway_clientes (nombre, telefono, direccion, email, notas, creado) "
        "VALUES (?,?,?,?,?,?) RETURNING id",
        (nombre.strip(), _txt(telefono), _txt(direccion), _txt(email), _txt(notas), _ahora()),
    ).fetchone()["id"]
    con.commit()
    con.close()
    return nuevo


def listar_clientes(texto=""):
    con = conectar()
    filas = [dict(f) for f in con.execute("SELECT * FROM amway_clientes ORDER BY lower(nombre)").fetchall()]
    con.close()
    texto = (texto or "").strip()
    if not texto:
        return filas
    buscado, numero = normalizar(texto), digitos(texto)
    return [c for c in filas
            if buscado in normalizar(c["nombre"]) or (numero and numero in digitos(c["telefono"]))]


def listar_asociados_simple():
    con = conectar()
    filas = con.execute("SELECT id, nombre, telefono, direccion FROM amway_asociados ORDER BY lower(nombre)").fetchall()
    con.close()
    return [dict(f) for f in filas]


def actualizar_cliente(cliente_id, nombre, telefono, direccion, email, notas):
    con = conectar()
    con.execute(
        "UPDATE amway_clientes SET nombre = ?, telefono = ?, direccion = ?, email = ?, notas = ? WHERE id = ?",
        (nombre.strip(), _txt(telefono), _txt(direccion), _txt(email), _txt(notas), cliente_id),
    )
    con.commit()
    con.close()


def eliminar_cliente(cliente_id):
    """Borra la ficha. Sus pedidos se conservan (tienen copiado el nombre y el teléfono)."""
    con = conectar()
    con.execute("DELETE FROM amway_clientes WHERE id = ?", (cliente_id,))
    con.commit()
    con.close()


def importar_clientes_existentes():
    """Crea la ficha de cada cliente que figura en las tablas mensuales y todavía no tiene ficha."""
    con = conectar()
    registros = con.execute(
        "SELECT nombre, telefono, direccion FROM amway_registros WHERE tipo = 'cliente' ORDER BY anio, mes, id"
    ).fetchall()
    fichas = con.execute("SELECT nombre, telefono FROM amway_clientes").fetchall()
    tels = {digitos(f["telefono"]) for f in fichas if f["telefono"]}
    nombres = {normalizar(f["nombre"]) for f in fichas}
    nuevos = {}
    for r in registros:
        tel = digitos(r["telefono"])
        clave = tel or normalizar(r["nombre"])
        if (tel and tel in tels) or (not tel and normalizar(r["nombre"]) in nombres):
            continue
        nuevos[clave] = (r["nombre"].strip(), _txt(r["telefono"]), _txt(r["direccion"]))
    con.executemany(
        "INSERT INTO amway_clientes (nombre, telefono, direccion, creado) VALUES (?,?,?,?)",
        [(n, t, d, _ahora()) for n, t, d in nuevos.values()],
    )
    con.commit()
    con.close()
    return len(nuevos)
