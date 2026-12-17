"""Pantallas de Amway para pedidos, stock, precios y fichas de clientes."""
from datetime import date

import pandas as pd
import streamlit as st

from amway import cumpleanos
from amway import datos_pedidos as dp
from amway import lista_precios as lp
from comun import whatsapp
from comun.formato import fecha as ver_fecha
from comun.formato import md, numero, pesos

MESES = ["Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio",
         "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre"]
NUEVO = "__nuevo__"


def _plata(label):
    return st.column_config.NumberColumn(label, format="localized")


def _tabla(filas, numericas, indice=None):
    """DataFrame con las columnas numéricas como números."""
    df = pd.DataFrame(filas)
    for c in numericas:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    return df.set_index(indice) if indice else df


def _o_guion(valor):
    """Monto ya formateado, o "—" si no hay dato (las tablas de Streamlit muestran "None" en las celdas vacías)."""
    return pesos(valor) if valor is not None and not pd.isna(valor) else "—"


def _productos_texto(items):
    """'2 Daily Plus y Lecitina E' para los mensajes."""
    return whatsapp.lista([f"{i['cantidad']} {i['producto']}" if i["cantidad"] > 1 else i["producto"] for i in items])


def mensajes_pedido(p, items):
    """[(botón, mensaje)] que tienen sentido según cómo está el pedido."""
    nombre = whatsapp.primer_nombre(p["nombre"])
    productos = _productos_texto(items)
    total = pesos(p["total"])
    mensajes = []
    if not p["entregado"]:
        if p["a_comprar"]:
            mensajes.append(("📲 Avisar que está encargado",
                             f"¡Hola {nombre}! 😊 Ya encargué tu pedido de Amway ({productos}). "
                             f"Apenas me llegue te aviso para coordinar la entrega. ¡Gracias!"))
        else:
            cobro = "Ya está pago. " if p["pagado"] else f"Total: {total}. "
            mensajes.append(("📲 Avisar que está listo",
                             f"¡Hola {nombre}! 😊 Ya tengo listo tu pedido de Amway: {productos}. {cobro}"
                             f"¿Cuándo te queda cómodo que te lo alcance?"))
    if not p["pagado"]:
        mensajes.append(("📲 Recordar el pago",
                         f"¡Hola {nombre}! ¿Cómo estás? Te escribo para recordarte el pago de tu pedido de Amway "
                         f"({productos}): {total}. Cuando puedas, avisame. ¡Gracias! 😊"))
    if p["pagado"] and p["entregado"]:
        mensajes.append(("📲 Agradecer la compra",
                         f"¡Hola {nombre}! Gracias por tu compra de Amway 😊 Espero que disfrutes {productos}. "
                         f"Cualquier consulta sobre cómo usarlos, escribime."))
    return mensajes


def _botones_whatsapp(telefono, mensajes, clave):
    if not mensajes:
        return
    if not whatsapp.numero_wp(telefono):
        st.caption(whatsapp.aviso_sin_numero(telefono))
        return
    with st.container(horizontal=True):
        for i, (etiqueta, texto) in enumerate(mensajes):
            whatsapp.boton(etiqueta, telefono, texto, key=f"{clave}_{i}")


# ---------------------------------------------------------------- LÍNEAS DE PRODUCTOS (pedido y compra)
def _agregar_linea(clave):
    lineas = st.session_state[clave]
    lineas.append(max(lineas) + 1 if lineas else 0)


def _quitar_linea(clave, uid):
    st.session_state[clave] = [u for u in st.session_state[clave] if u != uid]


def _etiqueta_producto(p):
    stock = int(p["stock"])
    return f"{p['nombre']}  ·  stock: {stock}" if stock > 0 else f"{p['nombre']}  ·  sin stock"


# ---------------------------------------------------------------- REGISTRAR PEDIDO
def _registrar_pedido():
    aviso = st.session_state.pop("aviso_pedido", None)
    if aviso:
        st.success(aviso[0])
        for texto in aviso[1]:
            st.warning(texto)
        if len(aviso) > 2 and aviso[2]:
            telefono, mensaje = aviso[2]
            if whatsapp.numero_wp(telefono):
                whatsapp.boton("📲 Mandarle la confirmación por WhatsApp", telefono, mensaje, key="ped_wp_confirmar")

    v = st.session_state.setdefault("ped_v", 0)   # al registrar cambia y el formulario queda vacío
    clientes = dp.listar_clientes()
    asociados = dp.listar_asociados_simple()
    personas = {NUEVO: None}
    personas.update({f"c{c['id']}": ("cliente", c) for c in clientes})
    personas.update({f"a{a['id']}": ("asociado", a) for a in asociados})

    def etiqueta(k):
        if k == NUEVO:
            return "➕ Cliente nuevo (cargarlo ahora)"
        tipo, p = personas[k]
        tel = f" · {p['telefono']}" if p.get("telefono") else ""
        return f"{p['nombre']}{tel}  ({'empresario' if tipo == 'asociado' else 'cliente'})"

    c1, c2 = st.columns([3, 1])
    sel = c1.selectbox("Cliente", list(personas), index=None, format_func=etiqueta, key=f"ped_persona_{v}",
                       placeholder="Elegí un cliente o empresario (podés escribir para buscar)")
    fecha = c2.date_input("Fecha", value=date.today(), format="DD/MM/YYYY", key=f"ped_fecha_{v}")

    nuevo = {}
    if sel == NUEVO:
        with st.container(border=True):
            st.caption("Datos del cliente nuevo. Queda guardado en las fichas de clientes. "
                       "(Los empresarios se dan de alta en la sección Asociados.)")
            n1, n2 = st.columns(2)
            nuevo["nombre"] = n1.text_input("Nombre y apellido *", key=f"ped_nn_{v}")
            nuevo["telefono"] = n2.text_input("Teléfono / WhatsApp", key=f"ped_nt_{v}")
            nuevo["direccion"] = st.text_input("Dirección", key=f"ped_nd_{v}")
    es_empresario = bool(sel) and sel != NUEVO and personas[sel][0] == "asociado"
    if es_empresario:
        st.info("Es empresario: se le cobra el precio empresario (sin ganancia para vos).")

    st.markdown("**Productos**")
    productos = dp.catalogo_con_stock()
    por_id = {p["id"]: p for p in productos}
    if not productos:
        st.warning("Todavía no hay productos en el catálogo. Cargalos en la sección Catálogo.")
        return

    clave_lineas = f"ped_lineas_{v}"
    st.session_state.setdefault(clave_lineas, [0])
    lineas, usados = [], {}
    for n, uid in enumerate(st.session_state[clave_lineas], start=1):
        with st.container(border=True, key=f"ped_linea_{v}_{uid}"):
            a, b, c, d = st.columns([5, 1.4, 2, 0.6], vertical_alignment="bottom")
            pid = a.selectbox(f"Producto {n}", list(por_id), index=None, key=f"ped_p_{v}_{uid}",
                              format_func=lambda i: _etiqueta_producto(por_id[i]),
                              placeholder="Buscá o elegí un producto")
            cant = b.number_input("Cantidad", min_value=1, value=1, step=1, key=f"ped_c_{v}_{uid}")
            p = por_id.get(pid)
            base = (p["precio_empresario"] if es_empresario else p["precio_cliente"]) if p else 0
            precio = c.number_input("Precio c/u ($)", min_value=0.0, value=float(base or 0), step=100.0,
                                    key=f"ped_pr_{v}_{uid}_{pid}_{es_empresario}")
            if len(st.session_state[clave_lineas]) > 1:
                d.button("✕", key=f"ped_x_{v}_{uid}", help="Quitar este producto",
                         on_click=_quitar_linea, args=(clave_lineas, uid))
            if p:
                ya = usados.get(pid, 0)
                hay = max(int(p["stock"]) - ya, 0)
                usados[pid] = ya + int(cant)
                costo = dp._costo(p["precio_empresario"])
                detalle = [f"Subtotal: **{pesos(precio * cant)}**", f"{numero((p['puntos'] or 0) * cant)} pts"]
                if costo is not None:
                    detalle.append(f"ganancia {pesos((precio - costo) * cant)}")
                else:
                    detalle.append("sin precio empresario cargado")
                if hay >= cant:
                    detalle.append(f"✅ en stock ({hay})")
                else:
                    detalle.append(f"⚠️ faltan {int(cant) - hay}: van a la lista para comprar")
                if not base:
                    detalle.append("❗ sin precio de venta en el catálogo")
                st.caption(md("  ·  ".join(detalle)))
                lineas.append({"producto_id": pid, "producto": p["nombre"], "cantidad": int(cant),
                               "precio": precio, "costo": costo, "puntos": float(p["puntos"] or 0)})

    st.button("➕ Agregar otro producto", key=f"ped_mas_{v}", on_click=_agregar_linea, args=(clave_lineas,))

    if lineas:
        total = sum(l["precio"] * l["cantidad"] for l in lineas)
        puntos = sum(l["puntos"] * l["cantidad"] for l in lineas)
        ganancia = sum((l["precio"] - l["costo"]) * l["cantidad"] for l in lineas if l["costo"] is not None)
        m1, m2, m3 = st.columns(3)
        m1.metric("Total del pedido", pesos(total))
        m2.metric("Puntos", numero(puntos))
        m3.metric("Tu ganancia", pesos(ganancia),
                  help="Precio de venta menos precio empresario. "
                       "No incluye productos sin precio empresario cargado.")

    e1, e2 = st.columns(2)
    pagado = e1.checkbox("Ya me lo pagó", key=f"ped_pg_{v}")
    entregado = e2.checkbox("Ya lo entregué", key=f"ped_en_{v}")
    notas = st.text_input("Notas (opcional)", key=f"ped_notas_{v}")

    if st.button("Registrar pedido", type="primary", key=f"ped_ok_{v}"):
        if not sel:
            st.error("Elegí el cliente.")
        elif sel == NUEVO and not nuevo["nombre"].strip():
            st.error("Escribí el nombre del cliente nuevo.")
        elif not lineas:
            st.error("Elegí al menos un producto.")
        else:
            if sel == NUEVO:
                cid = dp.agregar_cliente(nuevo["nombre"], nuevo["telefono"], nuevo["direccion"])
                tipo, persona = "cliente", {"id": cid, **nuevo}
            else:
                tipo, persona = personas[sel]
            pedido_id, faltantes = dp.registrar_pedido(
                fecha, tipo, persona["id"], persona["nombre"], persona.get("telefono"),
                persona.get("direccion"), lineas, pagado=pagado, entregado=entregado, notas=notas)
            avisos = [f"Falta comprar: {u} x {prod}. Quedó en la lista para comprar." for prod, u in faltantes]
            total = sum(l["precio"] * l["cantidad"] for l in lineas)
            estado = ("Algunos productos los tengo que encargar: apenas lleguen te aviso." if faltantes
                      else "Ya está entregado." if entregado else "Ya lo tengo, coordinamos la entrega.")
            confirmacion = (f"¡Hola {whatsapp.primer_nombre(persona['nombre'])}! 😊 Te confirmo tu pedido de Amway: "
                            f"{_productos_texto(lineas)}. Total: {pesos(total)}"
                            f"{' (ya está pago)' if pagado else ''}. {estado} ¡Gracias!")
            st.session_state["aviso_pedido"] = (
                f"Pedido #{pedido_id} registrado para {persona['nombre'].strip()}. "
                f"También quedó anotado en las ventas de {MESES[fecha.month - 1]}.", avisos,
                (persona.get("telefono"), confirmacion))
            st.session_state["ped_v"] = v + 1
            st.rerun()


# ---------------------------------------------------------------- LISTA DE PEDIDOS
def _marcar(pedido_id, campo, clave):
    dp.marcar_pedido(pedido_id, campo, st.session_state[clave])


def _estado(p):
    partes = ["✅ Pagado" if p["pagado"] else "💸 Sin pagar"]
    if p["entregado"]:
        partes.append("📦 Entregado")
    elif p["a_comprar"]:
        partes.append("🛒 Falta comprar")
    else:
        partes.append("🟢 Listo para entregar")
    return " · ".join(partes)


def _lista_pedidos():
    aviso = st.session_state.pop("aviso_lista_pedidos", None)
    if aviso:
        st.success(aviso)
    filtros = {
        "Pendientes": lambda p: not (p["pagado"] and p["entregado"]),
        "Sin pagar": lambda p: not p["pagado"],
        "Por entregar": lambda p: not p["entregado"],
        "Falta comprar": lambda p: p["a_comprar"] > 0,
        "Todos": lambda p: True,
    }
    c1, c2 = st.columns([3, 2])
    filtro = c1.radio("Mostrar", list(filtros), horizontal=True, key="ped_filtro")
    texto = c2.text_input("🔎 Buscar por nombre", key="ped_buscar")
    pedidos = [p for p in dp.listar_pedidos() if filtros[filtro](p)]
    if texto.strip():
        pedidos = [p for p in pedidos if texto.strip().lower() in p["nombre"].lower()]
    if not pedidos:
        st.info("No hay pedidos para mostrar.")
        return
    st.caption(f"{len(pedidos)} pedido(s)")
    items = dp.items_de_pedidos([p["id"] for p in pedidos[:100]])
    for p in pedidos[:100]:
        titulo = f"#{p['id']} · {ver_fecha(p['fecha'])} · {p['nombre']} · {pesos(p['total'])} · {_estado(p)}"
        with st.expander(md(titulo)):
            filas = [{"Producto": i["producto"], "Cant.": i["cantidad"], "Precio c/u": i["precio"],
                      "Subtotal": i["precio"] * i["cantidad"], "Puntos": i["puntos"] * i["cantidad"],
                      "Falta comprar": str(i["a_comprar"]) if i["a_comprar"] else ""}
                     for i in items.get(p["id"], [])]
            st.dataframe(_tabla(filas, ["Precio c/u", "Subtotal", "Puntos"]),
                         hide_index=True, width="stretch", column_config={
                "Precio c/u": _plata("Precio c/u"), "Subtotal": _plata("Subtotal"),
                "Puntos": st.column_config.NumberColumn("Puntos", format="localized")})
            m1, m2, m3 = st.columns(3)
            m1.metric("Total", pesos(p["total"]))
            m2.metric("Ganancia", pesos(p["ganancia"]),
                      help="Hay productos sin precio empresario: no se cuentan." if p["falta_costo"] else None)
            m3.metric("Puntos", numero(p["puntos"]))
            t1, t2, _ = st.columns([1, 1, 2])
            k1, k2 = f"ped_pagado_{p['id']}", f"ped_entregado_{p['id']}"
            t1.toggle("Pagado", value=bool(p["pagado"]), key=k1, on_change=_marcar, args=(p["id"], "pagado", k1))
            t2.toggle("Entregado", value=bool(p["entregado"]), key=k2,
                      on_change=_marcar, args=(p["id"], "entregado", k2))
            _botones_whatsapp(p["telefono"], mensajes_pedido(p, items.get(p["id"], [])), f"ped_wp_{p['id']}")
            if p["notas"]:
                st.caption(f"Notas: {p['notas']}")
            if p["a_comprar"] and p["entregado"]:
                st.warning("Está marcado como entregado pero todavía faltan productos por comprar.")
            with st.popover("🗑️ Eliminar pedido"):
                st.write("Lo descontado vuelve al stock y se quita de las ventas del mes.")
                if st.button("Sí, eliminar", key=f"ped_del_{p['id']}", type="primary"):
                    completos = dp.eliminar_pedido(p["id"])
                    extra = (" Con lo devuelto al stock se completaron: "
                             + ", ".join(f"#{i} {n}" for i, n in completos) + ".") if completos else ""
                    st.session_state["aviso_lista_pedidos"] = f"Pedido #{p['id']} eliminado.{extra}"
                    st.rerun()


# ---------------------------------------------------------------- QUIÉN ME DEBE / GANANCIAS
def _deudores():
    filas = dp.deudores()
    if not filas:
        st.success("Nadie te debe nada. 🎉")
        return
    st.metric("Total que te deben", pesos(sum(f["debe"] for f in filas)))
    for n, f in enumerate(filas):
        cuales = "tu pedido" if f["pedidos"] == 1 else f"tus {f['pedidos']} pedidos"
        mensaje = (f"¡Hola {whatsapp.primer_nombre(f['nombre'])}! ¿Cómo estás? Te escribo para recordarte el pago de "
                   f"{cuales} de Amway: {pesos(f['debe'])}. Cuando puedas, avisame. ¡Gracias! 😊")
        with st.container(border=True):
            c1, c2 = st.columns([3, 1.3], vertical_alignment="center")
            c1.markdown(md(f"**{f['nombre']}** debe **{pesos(f['debe'])}**  \n"
                           f"{f['pedidos']} pedido(s) · desde el {ver_fecha(f['desde'])}"))
            whatsapp.boton("📲 Recordar el pago", f["telefono"], mensaje, key=f"deu_wp_{n}", contenedor=c2,
                     ancho="stretch")


def _ganancias():
    hoy = date.today()
    c1, c2 = st.columns([1, 2])
    anio = int(c1.number_input("Año", min_value=2020, max_value=2100, value=hoy.year, step=1, key="gan_anio"))
    mes = c2.selectbox("Mes", [0] + list(range(1, 13)), index=hoy.month, key="gan_mes",
                       format_func=lambda m: "Todo el año" if m == 0 else MESES[m - 1])
    filas = dp.ganancias(anio, mes or None)
    if not filas:
        st.info("No hay pedidos en ese período.")
        return
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Vendido", pesos(sum(f["vendido"] or 0 for f in filas)))
    m2.metric("Te costó", pesos(sum(f["costo"] or 0 for f in filas)))
    m3.metric("Ganancia", pesos(sum(f["ganancia"] or 0 for f in filas)))
    m4.metric("Puntos", numero(sum(f["puntos"] or 0 for f in filas)))
    if any(f["falta_costo"] for f in filas):
        st.caption("⚠️ Algunos productos no tenían precio empresario cargado cuando se vendieron: "
                   "su ganancia no se cuenta.")
    st.subheader("Por producto")
    st.dataframe(_tabla([{
        "Producto": f["producto"], "Unidades": f["cantidad"], "Vendido": f["vendido"],
        "Costo": _o_guion(f["costo"]), "Ganancia": _o_guion(f["ganancia"]), "Puntos": f["puntos"]} for f in filas],
        ["Vendido", "Puntos"]),
        hide_index=True, width="stretch", column_config={
            "Vendido": _plata("Vendido"),
            "Puntos": st.column_config.NumberColumn("Puntos", format="localized")})


def seccion_pedidos():
    t1, t2, t3, t4 = st.tabs(["➕ Registrar pedido", "📋 Pedidos", "💸 Quién me debe", "📈 Ganancias"],
                                key="ped_pestana", on_change="rerun")
    with t1:
        _registrar_pedido()
    with t2:
        _lista_pedidos()
    with t3:
        _deudores()
    with t4:
        _ganancias()


# ---------------------------------------------------------------- STOCK
def _mi_stock():
    aviso = st.session_state.pop("aviso_stock", None)
    if aviso:
        st.success(aviso)
    productos = dp.catalogo_con_stock()
    con_stock = [p for p in productos if p["stock"] > 0]
    m1, m2, m3 = st.columns(3)
    m1.metric("Productos en stock", len(con_stock))
    m2.metric("Unidades", numero(sum(p["stock"] for p in con_stock)))
    m3.metric("Valor (a precio empresario)",
              pesos(sum(p["stock"] * (p["precio_empresario"] or 0) for p in con_stock)))

    c1, c2 = st.columns([2, 1])
    texto = c1.text_input("🔎 Buscar producto", key="stk_buscar")
    solo = c2.toggle("Solo los que tengo", value=bool(con_stock), key="stk_solo")
    vista = [p for p in productos if (not solo or p["stock"] > 0 or p["a_comprar"] > 0)
             and (not texto.strip() or texto.strip().lower() in p["nombre"].lower())]
    st.caption("Para cargar o corregir tu stock, cambiá la columna **En stock** con lo que tenés "
               "realmente y tocá Guardar. Desactivá \"Solo los que tengo\" para ver todo el catálogo.")
    if not vista:
        st.info("No hay productos para mostrar.")
        return
    df = pd.DataFrame([{"id": p["id"], "Producto": p["nombre"], "Categoría": p["categoria"],
                        "En stock": int(p["stock"]), "Faltan para pedidos": int(p["a_comprar"]),
                        "Precio empresario": _o_guion(p["precio_empresario"] or None)} for p in vista])
    df = df.set_index("id")
    with st.form("form_stock"):
        editado = st.data_editor(
            df, hide_index=True, width="stretch", key="stk_editor",
            disabled=["Producto", "Categoría", "Faltan para pedidos", "Precio empresario"],
            column_config={"En stock": st.column_config.NumberColumn("En stock", min_value=0, step=1)})
        guardar = st.form_submit_button("💾 Guardar conteo", type="primary")
    if guardar:
        nuevos = {int(i): int(editado.at[i, "En stock"] or 0) for i in editado.index
                  if int(editado.at[i, "En stock"] or 0) != int(df.at[i, "En stock"])}
        if not nuevos:
            st.info("No cambiaste ninguna cantidad.")
        else:
            cambios, completos = dp.ajustar_stock(nuevos)
            extra = (" Se completaron pedidos: " + ", ".join(f"#{i} {n}" for i, n in completos) + ".") \
                if completos else ""
            st.session_state["aviso_stock"] = f"Stock actualizado en {cambios} producto(s).{extra}"
            st.rerun()


def _registrar_compra():
    aviso = st.session_state.pop("aviso_compra", None)
    if aviso:
        st.success(aviso)
    v = st.session_state.setdefault("cmp_v", 0)
    productos = dp.catalogo_con_stock()
    por_id = {p["id"]: p for p in productos}
    st.caption("Cargá lo que le compraste a Amway. Se suma a tu stock y, si había pedidos esperando "
               "esos productos, se completan solos.")
    fecha = st.date_input("Fecha de la compra", value=date.today(), format="DD/MM/YYYY", key=f"cmp_fecha_{v}")
    clave = f"cmp_lineas_{v}"
    st.session_state.setdefault(clave, [0])
    lineas = []
    for n, uid in enumerate(st.session_state[clave], start=1):
        a, b, c, d = st.columns([5, 1.4, 2, 0.6], vertical_alignment="bottom")
        pid = a.selectbox(f"Producto {n}", list(por_id), index=None, key=f"cmp_p_{v}_{uid}",
                          format_func=lambda i: por_id[i]["nombre"], placeholder="Buscá o elegí un producto")
        cant = b.number_input("Cantidad", min_value=1, value=1, step=1, key=f"cmp_c_{v}_{uid}")
        base = por_id[pid]["precio_empresario"] if pid else 0
        costo = c.number_input("Costo c/u ($)", min_value=0.0, value=float(base or 0), step=100.0,
                               key=f"cmp_pr_{v}_{uid}_{pid}")
        if len(st.session_state[clave]) > 1:
            d.button("✕", key=f"cmp_x_{v}_{uid}", on_click=_quitar_linea, args=(clave, uid))
        if pid:
            lineas.append({"producto_id": pid, "cantidad": int(cant), "costo": costo or None})
    st.button("➕ Agregar otro producto", key=f"cmp_mas_{v}", on_click=_agregar_linea, args=(clave,))
    if lineas:
        st.metric("Total de la compra", pesos(sum(l["cantidad"] * (l["costo"] or 0) for l in lineas)))
    if st.button("Registrar compra", type="primary", key=f"cmp_ok_{v}"):
        if not lineas:
            st.error("Elegí al menos un producto.")
        else:
            completos = dp.registrar_compra(fecha, lineas)
            extra = (" Pedidos que quedaron listos para entregar: "
                     + ", ".join(f"#{i} {n}" for i, n in completos) + ".") if completos else ""
            st.session_state["aviso_compra"] = f"Compra registrada y stock actualizado.{extra}"
            st.session_state["cmp_v"] = v + 1
            st.rerun()


def _lista_para_comprar():
    aviso = st.session_state.pop("aviso_lista_compra", None)
    if aviso:
        st.success(aviso)
    filas = dp.lista_para_comprar()
    if not filas:
        st.success("No falta comprar nada para tus pedidos. 🎉")
        return
    st.dataframe(_tabla([{
        "Producto": f["producto"], "Cantidad": int(f["cantidad"]), "Para": f["para"],
        "Costo estimado": _o_guion((f["costo"] or 0) * int(f["cantidad"]) or None)} for f in filas], []),
        hide_index=True, width="stretch")
    st.metric("Total estimado", pesos(sum((f["costo"] or 0) * int(f["cantidad"]) for f in filas)))
    st.caption("Cuando hagas la compra, tocá el botón: se registra todo de una vez y los pedidos quedan "
               "listos para entregar. Si compraste otras cantidades, usá \"Registrar compra a Amway\".")
    if st.button("✅ Ya compré todo esto", type="primary", key="lista_comprada"):
        lineas = [{"producto_id": f["producto_id"], "cantidad": int(f["cantidad"]), "costo": f["costo"]}
                  for f in filas if f["producto_id"]]
        completos = dp.registrar_compra(date.today(), lineas, nota="Compra de la lista de pedidos")
        st.session_state["aviso_lista_compra"] = (
            "Compra registrada. Pedidos listos para entregar: "
            + (", ".join(f"#{i} {n}" for i, n in completos) or "ninguno") + ".")
        st.rerun()


COBERTURAS = {15: "2 semanas", 30: "1 mes", 60: "2 meses"}


def _pedido_sugerido():
    aviso = st.session_state.pop("aviso_sugerido", None)
    if aviso:
        st.success(aviso)
    st.caption("Lo que conviene pedirle a Amway: lo que falta para los pedidos de tus clientes, más lo que "
               "vendés seguido para que no te quedes sin stock (según tus ventas de los últimos 3 meses).")
    cobertura = st.segmented_control("Que el stock me alcance para", list(COBERTURAS), default=30,
                                     format_func=COBERTURAS.get, key="sug_cobertura") or 30
    filas = dp.pedido_sugerido(cobertura_dias=cobertura)
    if not filas:
        st.success("No hace falta pedir nada: tenés stock para lo que venís vendiendo y no hay pedidos esperando. 🎉")
        return
    v = st.session_state.setdefault("sug_v", 0)
    df = pd.DataFrame([{"producto_id": f["producto_id"], "Producto": f["producto"], "Vendidas (3 meses)": f["vendidas"],
                        "Por mes": f["por_mes"], "Stock": f["stock"], "Para pedidos": f["para_pedidos"],
                        "Pedir": f["sugerido"], "Costo c/u": f["costo"], "Puntos c/u": f["puntos"]} for f in filas])
    with st.form(f"form_sugerido_{v}_{cobertura}"):
        editado = st.data_editor(
            df, hide_index=True, width="stretch", key=f"ed_sugerido_{v}_{cobertura}",
            disabled=[c for c in df.columns if c != "Pedir"],
            column_order=[c for c in df.columns if c != "producto_id"],
            column_config={"Pedir": st.column_config.NumberColumn("Pedir", min_value=0, step=1,
                                                                  help="Cambiá la cantidad si querés"),
                           "Costo c/u": _plata("Costo c/u"), "Por mes": st.column_config.NumberColumn(format="%.1f")})
        c1, c2 = st.columns(2)
        c1.form_submit_button("🔄 Recalcular el total", width="stretch")
        llego = c2.form_submit_button("✅ Ya llegó este pedido: sumarlo al stock", type="primary", width="stretch")
    total = sum((r["Costo c/u"] or 0) * r["Pedir"] for _, r in editado.iterrows() if not pd.isna(r["Costo c/u"]))
    puntos = sum(r["Puntos c/u"] * r["Pedir"] for _, r in editado.iterrows())
    c1, c2, c3 = st.columns(3)
    c1.metric("Productos", int((editado["Pedir"] > 0).sum()))
    c2.metric("Costo estimado", pesos(total))
    c3.metric("Puntos", numero(puntos, 1))
    if editado["Costo c/u"].isna().any():
        st.caption("Algunos productos no tienen precio empresario cargado: no suman al costo estimado.")
    with st.expander("📋 Lista para copiar (WhatsApp, notas o la web de Amway)"):
        st.code("\n".join(f"{int(r['Pedir'])} x {r['Producto']}" for _, r in editado.iterrows() if r["Pedir"] > 0),
                language=None)
    if llego:
        lineas = [{"producto_id": int(r["producto_id"]), "cantidad": int(r["Pedir"]),
                   "costo": None if pd.isna(r["Costo c/u"]) else float(r["Costo c/u"])}
                  for _, r in editado.iterrows() if r["Pedir"] and r["Pedir"] > 0]
        completos = dp.registrar_compra(date.today(), lineas, nota="Pedido sugerido")
        st.session_state["aviso_sugerido"] = (
            f"Se sumaron {sum(l['cantidad'] for l in lineas)} unidades al stock."
            + (" Pedidos listos para entregar: " + ", ".join(f"#{i} {n}" for i, n in completos) + "."
               if completos else ""))
        st.session_state["sug_v"] = v + 1
        st.rerun()


def seccion_stock():
    t1, t2, t3, t4 = st.tabs(["📦 Mi stock", "🛒 Registrar compra a Amway", "📝 Lista para comprar",
                              "🧠 Pedido sugerido"], key="stock_pestana", on_change="rerun")
    with t1:
        _mi_stock()
    with t2:
        _registrar_compra()
    with t3:
        _lista_para_comprar()
    with t4:
        _pedido_sugerido()


# ---------------------------------------------------------------- PRECIOS Y PUNTOS (catálogo)
def tabla_precios():
    aviso = st.session_state.pop("aviso_precios", None)
    if aviso:
        st.success(aviso)
    productos = dp.catalogo_con_stock()
    if not productos:
        st.info("Todavía no hay productos en el catálogo.")
        return
    faltan = sum(1 for p in productos if not p["precio_empresario"])
    st.caption(f"Completá precio empresario y puntos como en una planilla y tocá Guardar "
               f"(un 0 significa que todavía no está cargado). "
               f"Faltan precio empresario: **{faltan}** de {len(productos)} productos.")
    categorias = sorted({p["categoria"] for p in productos if p["categoria"]})
    c1, c2, c3 = st.columns([2, 1.3, 1.2])
    texto = c1.text_input("🔎 Buscar producto", key="pre_buscar")
    cat = c2.selectbox("Categoría", ["Todas"] + categorias, key="pre_cat")
    solo_faltan = c3.toggle("Solo sin precio empresario", key="pre_faltan")
    vista = [p for p in productos
             if (cat == "Todas" or p["categoria"] == cat)
             and (not solo_faltan or not p["precio_empresario"])
             and (not texto.strip() or texto.strip().lower() in p["nombre"].lower())]
    if not vista:
        st.info("No hay productos que coincidan.")
        return
    df = pd.DataFrame([{
        "id": p["id"], "Producto": p["nombre"], "Categoría": p["categoria"],
        "Precio cliente": p["precio_cliente"] or 0, "Precio empresario": p["precio_empresario"] or 0,
        "Puntos": p["puntos"] or 0,
        "Ganancia x unidad": _o_guion((p["precio_cliente"] - p["precio_empresario"])
                                      if p["precio_empresario"] and p["precio_cliente"] else None),
    } for p in vista])
    df = _tabla(df.to_dict("records"), ["Precio cliente", "Precio empresario", "Puntos"], indice="id")
    with st.form("form_precios"):
        editado = st.data_editor(
            df, hide_index=True, width="stretch", height=min(38 + 35 * len(df), 600), key="pre_editor",
            disabled=["Producto", "Categoría", "Ganancia x unidad"],
            column_config={
                "Precio cliente": st.column_config.NumberColumn("Precio cliente", min_value=0, step=100,
                                                                format="localized"),
                "Precio empresario": st.column_config.NumberColumn("Precio empresario", min_value=0, step=100,
                                                                   format="localized"),
                "Puntos": st.column_config.NumberColumn("Puntos", min_value=0, step=0.5, format="localized"),
            })
        guardar = st.form_submit_button("💾 Guardar precios y puntos", type="primary")
    if guardar:
        def limpio(v):
            return None if v is None or pd.isna(v) or float(v) == 0 else float(v)
        cambios = []
        for i in editado.index:
            nuevo = tuple(limpio(editado.at[i, c]) for c in ("Precio cliente", "Precio empresario", "Puntos"))
            viejo = tuple(limpio(df.at[i, c]) for c in ("Precio cliente", "Precio empresario", "Puntos"))
            if nuevo != viejo:
                cambios.append((int(i), *nuevo))
        if not cambios:
            st.info("No cambiaste ningún precio.")
        else:
            dp.actualizar_precios(cambios)
            st.session_state["aviso_precios"] = f"Se guardaron {len(cambios)} producto(s)."
            st.rerun()


# ---------------------------------------------------------------- FICHAS DE CLIENTES
def fichas_clientes():
    cumpleanos.preparar()
    aviso = st.session_state.pop("aviso_clientes", None)
    if aviso:
        st.success(aviso)
    c1, c2 = st.columns([2, 1], vertical_alignment="bottom")
    texto = c1.text_input("🔎 Buscar cliente", placeholder="Nombre o teléfono", key="cli_buscar")
    if c2.button("🔄 Importar clientes de las tablas mensuales",
                 help="Crea la ficha de quienes figuran como clientes en las ventas de algún mes y no tienen ficha."):
        st.session_state["aviso_clientes"] = f"Se crearon {dp.importar_clientes_existentes()} fichas nuevas."
        st.rerun()

    with st.expander("➕ Cliente nuevo"):
        with st.form("form_cliente_amway", clear_on_submit=True):
            a, b = st.columns(2)
            nombre = a.text_input("Nombre y apellido *")
            telefono = b.text_input("Teléfono / WhatsApp")
            direccion = st.text_input("Dirección")
            cumple = cumpleanos.campos("cli_nuevo_cumple")
            if st.form_submit_button("Guardar cliente", type="primary"):
                if not nombre.strip():
                    st.error("El nombre es obligatorio.")
                else:
                    nuevo = dp.agregar_cliente(nombre, telefono, direccion)
                    cumpleanos.guardar("cliente", nuevo, *cumple)
                    st.session_state["aviso_clientes"] = f"Cliente guardado: {nombre.strip()}."
                    st.rerun()

    clientes = dp.listar_clientes(texto)
    if not clientes:
        st.info("No hay clientes que coincidan." if texto.strip() else
                "Todavía no hay fichas de clientes. Podés importarlas de las tablas mensuales.")
        return
    st.caption(f"{len(clientes)} cliente(s)")
    for c in clientes[:100]:
        cid = c["id"]
        with st.expander(f"{c['nombre']} · {c['telefono'] or 'sin teléfono'}"):
            with st.form(f"form_cli_{cid}"):
                a, b = st.columns(2)
                n = a.text_input("Nombre y apellido", value=c["nombre"], key=f"cn_n_{cid}")
                t = b.text_input("Teléfono / WhatsApp", value=c["telefono"] or "", key=f"cn_t_{cid}")
                a, b = st.columns(2)
                d = a.text_input("Dirección", value=c["direccion"] or "", key=f"cn_d_{cid}")
                e = b.text_input("Email", value=c["email"] or "", key=f"cn_e_{cid}")
                cumple = cumpleanos.campos(f"cn_cumple_{cid}", c.get("cumple_dia"), c.get("cumple_mes"))
                no = st.text_area("Notas", value=c["notas"] or "", key=f"cn_no_{cid}")
                g1, g2 = st.columns(2)
                guardar = g1.form_submit_button("Guardar cambios", type="primary")
                borrar = g2.form_submit_button("Eliminar ficha")
            if guardar:
                if not n.strip():
                    st.error("El nombre es obligatorio.")
                else:
                    dp.actualizar_cliente(cid, n, t, d, e, no)
                    cumpleanos.guardar("cliente", cid, *cumple)
                    st.session_state["aviso_clientes"] = "Ficha actualizada."
                    st.rerun()
            if borrar:
                dp.eliminar_cliente(cid)
                st.session_state["aviso_clientes"] = f"Ficha eliminada: {c['nombre']} (sus pedidos se conservan)."
                st.rerun()


# ---------------------------------------------------------------- ACTUALIZAR DESDE LA LISTA PDF
@st.cache_data(show_spinner="Leyendo la lista de precios…", max_entries=3)
def _leer_lista(contenido):
    return lp.leer_pdf(contenido)


def _cambio(antes, despues, plata=True):
    f = pesos if plata else numero
    a = f(antes) if antes else "—"
    d = f(despues) if despues else "—"
    return d if a == d else f"{a} → {d}"


def actualizar_desde_pdf():
    aviso = st.session_state.pop("aviso_lista_pdf", None)
    if aviso:
        st.success(aviso)
    st.caption("Subí la **lista de precios de Empresarios** que te da Amway (PDF). Trae precio cliente, "
               "precio empresario, puntos y VNS de cada producto. Antes de cambiar nada te muestro qué se va "
               "a actualizar. Los pedidos ya registrados no cambian: guardan el precio del momento.")
    archivo = st.file_uploader("Lista de precios (PDF)", type=["pdf"], key="lp_pdf")
    oficiales = st.toggle("Usar los nombres oficiales de la lista", value=True, key="lp_nombres",
                          help="Si lo desactivás, los productos que ya tenés conservan el nombre actual.")
    if not archivo:
        return
    try:
        lista = _leer_lista(archivo.getvalue())
    except Exception as e:
        st.error(f"No pude leer el PDF: {e}")
        return
    if not lista:
        st.error("No encontré productos en ese PDF. ¿Es la lista de precios de Amway?")
        return
    if all(p["precio_empresario"] is None for p in lista):
        st.warning("Esta lista no trae precio empresario (parece la de Clientes). "
                   "Solo se van a actualizar los precios al público.")

    plan = lp.planificar(lista, usar_nombres_oficiales=oficiales)
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("En la lista", len(lista))
    m2.metric("A actualizar", len(plan["actualizar"]))
    m3.metric("Nuevos", len(plan["nuevos"]))
    m4.metric("Sin cambios", plan["sin_cambios"])
    por_cat = {}
    for p in lista:
        por_cat[p["categoria"] or "Sin categoría"] = por_cat.get(p["categoria"] or "Sin categoría", 0) + 1
    st.caption(" · ".join(f"{c}: {n}" for c, n in por_cat.items()))

    if plan["actualizar"]:
        with st.expander(f"Ver los {len(plan['actualizar'])} productos que cambian"):
            st.dataframe(pd.DataFrame([{
                "Producto": nuevo.get("nombre", actual["nombre"]),
                "Precio cliente": _cambio(actual["precio_cliente"], nuevo.get("precio_cliente", actual["precio_cliente"])),
                "Precio empresario": _cambio(actual["precio_empresario"],
                                             nuevo.get("precio_empresario", actual["precio_empresario"])),
                "Puntos": _cambio(actual["puntos"], nuevo.get("puntos", actual["puntos"]), plata=False),
                "Antes se llamaba": actual["nombre"] if "nombre" in cambios else "",
            } for actual, nuevo, cambios in plan["actualizar"]]), hide_index=True, width="stretch")
    if plan["nuevos"]:
        with st.expander(f"Ver los {len(plan['nuevos'])} productos nuevos"):
            st.dataframe(pd.DataFrame([{
                "Producto": p["nombre"], "Código": p["codigo"], "Categoría": p["categoria"],
                "Línea": p["subcategoria"] or "", "Precio cliente": _o_guion(p["precio_cliente"]),
                "Precio empresario": _o_guion(p["precio_empresario"]),
                "Puntos": numero(p["puntos"], 2) if p["puntos"] is not None else "—",
            } for p in plan["nuevos"]]), hide_index=True, width="stretch")
    if plan["fuera_de_lista"]:
        st.caption("No figuran en la lista (se dejan como están): "
                   + ", ".join(c["nombre"] for c in plan["fuera_de_lista"]) + ".")

    if not plan["actualizar"] and not plan["nuevos"]:
        st.success("El catálogo ya está igual que la lista. No hay nada para actualizar.")
        return
    if st.button(f"✅ Aplicar: actualizar {len(plan['actualizar'])} y agregar {len(plan['nuevos'])}",
                 type="primary", key="lp_aplicar"):
        actualizados, agregados = lp.aplicar(plan)
        st.session_state["aviso_lista_pdf"] = (f"Catálogo actualizado: {actualizados} producto(s) actualizados "
                                               f"y {agregados} nuevos.")
        st.rerun()
