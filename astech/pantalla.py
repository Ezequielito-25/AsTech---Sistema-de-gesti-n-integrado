"""AsTech - Tienda informática y servicio técnico: productos, clientes, operaciones,
estadísticas y presupuestos en PDF."""
from datetime import date, timedelta
import re

import pandas as pd
import streamlit as st

from astech import datos as db
from astech import caja, dolar, reporte, taller
from astech.importar import render_importador
from astech.pdf_presupuesto import generar_presupuesto
from comun import escaner, ui
from comun import whatsapp
from comun.formato import dolares, md, pesos
from comun.formato import fecha as ver_fecha


def limpiar_wp(numero):
    """Deja solo dígitos para poder armar el link de WhatsApp."""
    return re.sub(r"\D", "", numero or "")


# ---------------------------------------------------------------- WHATSAPP
def _monto_texto(ars, usd):
    """'$ 50.000 + US$ 20' (solo lo que corresponde)."""
    partes = [pesos(ars)] if (ars or 0) > 0.005 else []
    if (usd or 0) > 0.005:
        partes.append(dolares(usd))
    return " + ".join(partes) or pesos(0)


def _resumir(texto, largo=70):
    texto = " ".join((texto or "").split())
    return texto if len(texto) <= largo else texto[:largo].rsplit(" ", 1)[0] + "…"


def mensajes_operacion(nombre, op):
    """[(botón, mensaje)] según la operación: equipo listo, saldo pendiente o agradecimiento."""
    n = whatsapp.primer_nombre(nombre)
    deuda_ars = (op["monto_ars"] or 0) - (op["pagado_ars"] or 0)
    deuda_usd = (op["monto_usd"] or 0) - (op["pagado_usd"] or 0)
    debe = deuda_ars > 0.005 or deuda_usd > 0.005
    saldo = _monto_texto(deuda_ars, deuda_usd)
    mensajes = []
    if op["tipo"] == "reparacion":
        que = f" ({_resumir(op['descripcion'])})" if op.get("descripcion") else ""
        cobro = f"El saldo a abonar es {saldo}. " if debe else ""
        mensajes.append(("📲 Avisar que está listo",
                         f"¡Hola {n}! 😊 Te escribo de AsTech: tu equipo ya está listo{que}. {cobro}"
                         f"Podés pasar a retirarlo cuando quieras."))
    if debe:
        que = "compra" if op["tipo"] == "venta" else "reparación"
        mensajes.append(("📲 Recordar el pago",
                         f"¡Hola {n}! ¿Cómo estás? Te escribo de AsTech para recordarte el saldo pendiente de tu "
                         f"{que} del {ver_fecha(op['fecha'])}: {saldo}. Cuando puedas, avisame. ¡Gracias!"))
    elif op["tipo"] == "venta":
        mensajes.append(("📲 Agradecer la compra",
                         f"¡Hola {n}! Gracias por tu compra en AsTech 😊 Cualquier consulta o si necesitás "
                         f"algo más, escribime."))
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


def _mostrar_tabla(df, columnas):
    """Tabla con títulos en castellano, plata con formato argentino y fechas DD/MM/AAAA."""
    df = df.rename(columns=columnas)
    if "Tipo" in df.columns:
        df["Tipo"] = df["Tipo"].map({"venta": "Venta", "reparacion": "Reparación"}).fillna(df["Tipo"])
    for col in ("Descripción", "WhatsApp"):
        if col in df.columns:
            df[col] = df[col].fillna("")
    config = {c: st.column_config.NumberColumn(c, format="localized")
              for c in df.columns if "ARS" in c or "USD" in c}
    if "Fecha" in df.columns:
        df["Fecha"] = pd.to_datetime(df["Fecha"]).dt.date
        config["Fecha"] = st.column_config.DateColumn("Fecha", format="DD/MM/YYYY")
    st.dataframe(df, hide_index=True, width="stretch", column_config=config)


def _etiquetas_productos(productos):
    """{texto para la lista: producto}. Si dos productos tienen la misma descripción, se distinguen
    por número de serie o por número de producto (si no, uno tapaba al otro en la lista)."""
    repetidas = {}
    for p in productos:
        repetidas[p["descripcion"]] = repetidas.get(p["descripcion"], 0) + 1
    etiquetas = {}
    for p in productos:
        texto = p["descripcion"]
        if repetidas[texto] > 1:
            texto += f" · serie {p['numero_serie']}" if p["numero_serie"] else f" · #{p['id']}"
        if texto in etiquetas:
            texto += f" · #{p['id']}"
        etiquetas[texto] = p
    return etiquetas


def _escanear_para_vender(nombres, v):
    """Escanear un producto lo suma a la venta (si ya estaba, suma una unidad)."""
    error = st.session_state.pop("op_scan_error", None)
    if error:
        st.warning(error)
    codigo = escaner.escanear(f"op_scan_{v}", "📷 Escanear producto",
                              "Apuntá al código de barras del producto y sacá la foto.")
    if not codigo:
        return
    p = db.producto_por_codigo(codigo)
    nombre = next((n for n, q in nombres.items() if p and q["id"] == p["id"]), None)
    if not nombre:
        st.session_state["op_scan_error"] = (f"Ningún producto tiene el código {codigo}. Cargalo en Productos "
                                             f"(o agregale el código a uno que ya tengas).")
    else:
        elegidos = list(st.session_state.get(f"op_prod_{v}") or [])
        if nombre in elegidos:
            clave = f"cant_{p['id']}_{v}"
            st.session_state[clave] = int(st.session_state.get(clave, 1)) + 1
        else:
            st.session_state[f"op_prod_{v}"] = elegidos + [nombre]
    st.rerun()


# =====================================================================
# 1. PRODUCTOS
# =====================================================================
def _productos():
    st.title("Productos")
    dolar.barra()
    render_importador()
    dolar.actualizar_precios()

    codigo = escaner.escanear("prod_scan", "📷 Escanear código de barras",
                              "Apuntá al código de barras de la caja y sacá la foto.")
    if codigo:
        existente = db.producto_por_codigo(codigo)
        if existente:
            st.session_state["buscar_producto"] = codigo
            st.session_state["aviso_producto"] = f"Ese código ya está cargado: {existente['descripcion']}."
        else:
            st.session_state["prod_codigo_nuevo"] = codigo
            st.session_state["aviso_codigo"] = f"Código {codigo} leído: completá los datos del producto nuevo."
        st.rerun()
    aviso_codigo = st.session_state.pop("aviso_codigo", None)
    if aviso_codigo:
        st.info(aviso_codigo)

    with st.form("form_producto", clear_on_submit=True):
        descripcion = st.text_input("Descripción del producto *")
        c1, c2 = st.columns(2)
        numero_serie = c1.text_input("Número de serie (opcional)")
        codigo_barras = c2.text_input("Código de barras (opcional)", key="prod_codigo_nuevo",
                                      help="Escaneado con la cámara, con un lector USB o escrito a mano")
        c1, c2 = st.columns(2)
        precio_ars = c1.number_input("Precio en pesos (ARS)", min_value=0.0, step=100.0,
                                     help="Si lo dejás en 0 y cargás el precio en dólares, se calcula con el dólar del día")
        precio_usd = c2.number_input("Precio en dólares (USD)", min_value=0.0, step=1.0)
        c1, c2 = st.columns(2)
        stock = c1.number_input("Stock (unidades)", min_value=0, step=1, value=None,
                                placeholder="Vacío = no llevar stock",
                                help="Dejalo vacío para productos o servicios que no necesitás contar")
        stock_min = c2.number_input("Avisar cuando queden", min_value=0, step=1, value=1)
        imagen = st.file_uploader("Imagen del producto", type=["png", "jpg", "jpeg", "webp"])
        if st.form_submit_button("Guardar producto", type="primary"):
            repetido = db.producto_por_codigo(codigo_barras) if codigo_barras.strip() else None
            if not descripcion.strip():
                st.error("La descripción es obligatoria.")
            elif repetido:
                st.error(f"Ese código de barras ya es de otro producto: {repetido['descripcion']}.")
            else:
                aviso_dolar = ""
                if precio_ars <= 0 and precio_usd > 0:
                    casa, venta = dolar.dolar_hoy()
                    if venta:
                        precio_ars = dolar.precio_en_pesos(precio_usd, venta, float(db.leer_config("dolar_ajuste", 0)),
                                                           int(db.leer_config("dolar_redondeo", 100)))
                        aviso_dolar = f" Precio en pesos calculado con el dólar {dolar.CASAS[casa]}: {pesos(precio_ars)}."
                nombre_img = db.guardar_imagen(imagen)
                db.agregar_producto(descripcion.strip(), precio_ars, precio_usd, nombre_img,
                                    numero_serie=numero_serie.strip(),
                                    stock=int(stock) if stock is not None else None, stock_minimo=int(stock_min),
                                    codigo_barras=codigo_barras)
                st.success(md("Producto guardado." + aviso_dolar))

    st.subheader("Catálogo")
    aviso = st.session_state.pop("aviso_producto", None)
    if aviso:
        st.success(aviso)
    c1, c2 = st.columns([3, 1], vertical_alignment="bottom")
    busqueda_p = c1.text_input("🔎 Buscar producto", placeholder="Nombre, número de serie o código de barras",
                               key="buscar_producto")
    solo_bajo = c2.toggle("Solo por agotarse", key="prod_bajo_stock")
    productos = db.buscar_productos(busqueda_p)
    if solo_bajo:
        productos = [p for p in productos if db.bajo_stock(p)]
    if not productos:
        if busqueda_p.strip():
            st.info("No encontré productos con esa búsqueda.")
        else:
            st.info("Todavía no hay productos cargados.")
    ventas_por_producto = db.ventas_por_producto() if productos else {}
    for p in productos:
        col_img, col_txt = st.columns([1, 4])
        foto = db.leer_imagen(p["imagen"])
        if foto:
            col_img.image(foto, width=120)
        col_txt.markdown(
            f"**{p['descripcion']}**  \n"
            f"Serie: {p['numero_serie'] or 'sin número de serie'}"
            + (f" · Código: {p['codigo_barras']}" if p.get("codigo_barras") else "") + "  \n"
            f"{md(pesos(p['precio_ars']))} · {md(dolares(p['precio_usd']))}  \n"
            + (f"{'⚠️ ' if db.bajo_stock(p) else ''}**Stock: {p['stock']}**"
               + (" (por agotarse)" if db.bajo_stock(p) else "") + "  \n" if p["stock"] is not None else "")
            + f"Cargado el {ver_fecha(p['creado'])}"
        )
        with col_txt.expander("Ver historial y editar"):
            ventas = ventas_por_producto.get(p["id"], [])
            if ventas:
                st.markdown("**Ventas de este producto**")
                _mostrar_tabla(pd.DataFrame(ventas), {
                    "fecha": "Fecha", "cliente": "Cliente", "telefono_wp": "WhatsApp",
                    "cantidad": "Cant.", "precio_ars": "Precio ARS", "precio_usd": "Precio USD"})
            else:
                st.caption("Todavía no se vendió este producto.")

            with st.form(f"form_stock_{p['id']}", clear_on_submit=True):
                c1, c2 = st.columns([2, 1], vertical_alignment="bottom")
                ingreso = c1.number_input("📦 Ingresó mercadería (unidades)", min_value=1, step=1, value=1,
                                          key=f"ing_{p['id']}")
                if c2.form_submit_button("Sumar al stock", width="stretch"):
                    db.sumar_stock(p["id"], int(ingreso))
                    st.session_state["aviso_producto"] = (f"Stock de {p['descripcion']}: "
                                                          f"{(p['stock'] or 0) + int(ingreso)} unidades.")
                    st.rerun()

            with st.form(f"form_editar_producto_{p['id']}"):
                st.markdown("**Editar producto**")
                e_desc = st.text_input("Descripción *", value=p["descripcion"], key=f"pd_{p['id']}")
                c1, c2 = st.columns(2)
                e_serie = c1.text_input("Número de serie", value=p["numero_serie"] or "",
                                        key=f"ps_{p['id']}")
                e_codigo = c2.text_input("Código de barras", value=p.get("codigo_barras") or "",
                                         key=f"pcb_{p['id']}")
                c1, c2 = st.columns(2)
                e_ars = c1.number_input("Precio ARS", min_value=0.0, step=100.0,
                                        value=float(p["precio_ars"]), key=f"par_{p['id']}")
                e_usd = c2.number_input("Precio USD", min_value=0.0, step=1.0,
                                        value=float(p["precio_usd"]), key=f"pusd_{p['id']}")
                c1, c2 = st.columns(2)
                e_stock = c1.number_input("Stock (unidades)", min_value=0, step=1, value=p["stock"],
                                          placeholder="Vacío = no llevar stock", key=f"pst_{p['id']}")
                e_min = c2.number_input("Avisar cuando queden", min_value=0, step=1,
                                        value=int(p["stock_minimo"] if p["stock_minimo"] is not None else 1),
                                        key=f"pmin_{p['id']}")
                e_img = st.file_uploader("Cambiar imagen (opcional)",
                                         type=["png", "jpg", "jpeg", "webp"], key=f"pi_{p['id']}")
                if st.form_submit_button("Guardar cambios del producto", type="primary"):
                    repetido = db.producto_por_codigo(e_codigo) if e_codigo.strip() else None
                    if not e_desc.strip():
                        st.error("La descripción es obligatoria.")
                    elif repetido and repetido["id"] != p["id"]:
                        st.error(f"Ese código de barras ya es de otro producto: {repetido['descripcion']}.")
                    else:
                        nombre_img = db.guardar_imagen(e_img) if e_img else p["imagen"]
                        db.actualizar_producto(p["id"], e_desc.strip(), e_ars, e_usd,
                                               e_serie.strip(), nombre_img,
                                               int(e_stock) if e_stock is not None else None, int(e_min),
                                               codigo_barras=e_codigo)
                        st.success("Producto actualizado.")

            st.markdown("**Eliminar producto**")
            if ventas:
                st.caption("Las ventas ya registradas de este producto no se borran: "
                           "conservan la descripción y el precio con que se vendió.")
            confirmar = st.checkbox("Entiendo que esta acción no se puede deshacer",
                                    key=f"conf_del_prod_{p['id']}")
            if st.button("🗑️ Eliminar producto", disabled=not confirmar, key=f"del_prod_{p['id']}"):
                db.eliminar_producto(p["id"])
                st.session_state["aviso_producto"] = f"Producto eliminado: {p['descripcion']}."
                st.rerun()

# =====================================================================
# 2. CLIENTES Y OPERACIONES
# =====================================================================
def _historial_cliente(cli, ops):
    """Todo lo del cliente de un vistazo: compras, reparaciones, garantías, equipos en el taller y deuda."""
    if not ops:
        return
    r = db.resumen_cliente(ops)
    st.markdown(md(f"**Historial de {cli['nombre']}** · cliente desde {ver_fecha(r['primera'])}"
                   f" · última visita {ver_fecha(r['ultima'])}"))
    c1, c2, c3 = st.columns(3)
    c1.metric(f"Compras ({r['ventas']})", _monto_texto(r["comprado_ars"], r["comprado_usd"]))
    c2.metric(f"Reparaciones ({r['reparaciones']})", _monto_texto(r["reparado_ars"], r["reparado_usd"]))
    debe = r["debe_ars"] > 0.5 or r["debe_usd"] > 0.005
    c3.metric("Debe", _monto_texto(r["debe_ars"], r["debe_usd"]) if debe else "Nada 👌")
    for o in r["en_taller"]:
        st.info(md(f"🔧 En el taller: {o['equipo'] or 'equipo'} (orden #{o['id']}) · "
                   f"{taller.etiqueta_estado(o['estado'])} · hace {db.dias_en_estado(o)} días"))
    for o in r["garantias"]:
        st.success(md(f"🛡️ Garantía vigente: {o['equipo'] or 'reparación'} (orden #{o['id']}) hasta el "
                      f"{ver_fecha(o['garantia_hasta'])}"))
    filas = []
    for o in ops:
        if o["tipo"] == "venta":
            detalle, estado = o.get("productos") or o.get("descripcion") or "", ""
        else:
            detalle = " · ".join(x for x in (o.get("equipo"), o.get("descripcion")) if x)
            estado = taller.etiqueta_estado(o["estado"]) if o.get("estado") else ""
        debe_op = _monto_texto(max((o["monto_ars"] or 0) - (o["pagado_ars"] or 0), 0),
                               max((o["monto_usd"] or 0) - (o["pagado_usd"] or 0), 0))
        filas.append({"N°": o["id"], "Fecha": date.fromisoformat(o["fecha"]),
                      "Tipo": "Compra" if o["tipo"] == "venta" else "Reparación", "Detalle": detalle,
                      "Estado": estado, "Total": _monto_texto(o["monto_ars"], o["monto_usd"]),
                      "Debe": "" if debe_op == pesos(0) else debe_op})
    st.dataframe(pd.DataFrame(filas), hide_index=True, width="stretch",
                 column_config={"Fecha": st.column_config.DateColumn(format="DD/MM/YYYY")})



def _clientes():
    st.title("Clientes y operaciones")
    tab_buscar, tab_nuevo, tab_op, tab_pago = st.tabs(
        ["Buscar y editar", "Cliente nuevo", "Registrar compra o reparación", "Registrar pago"]
    )

    # ---- Buscar y editar clientes y sus operaciones ----
    with tab_buscar:
        aviso = st.session_state.pop("aviso_eliminado", None)
        if aviso:
            st.success(aviso)
        busqueda = st.text_input("🔎 Buscar cliente",
                                 placeholder="Apellido, nombre o número de WhatsApp",
                                 key="buscar_cliente")
        resultados = db.buscar_clientes(busqueda)
        if not resultados:
            if busqueda.strip():
                st.info("No encontré clientes con esa búsqueda.")
            else:
                st.info("Todavía no hay clientes cargados.")
        else:
            opciones_b = {f"{c['nombre']} · {c['telefono_wp'] or 'sin WhatsApp'}": c for c in resultados}
            elegido = st.selectbox(f"Clientes encontrados ({len(resultados)})",
                                   list(opciones_b.keys()), key="cliente_a_editar")
            cli = opciones_b[elegido]

            with st.form(f"form_editar_cliente_{cli['id']}"):
                st.markdown("**Datos del cliente**")
                e_nombre = st.text_input("Nombre y apellido *", value=cli["nombre"])
                c1, c2 = st.columns(2)
                e_wp = c1.text_input("WhatsApp (con código de área)", value=cli["telefono_wp"] or "")
                e_email = c2.text_input("Email", value=cli["email"] or "")
                e_dir = st.text_input("Dirección", value=cli["direccion"] or "")
                if st.form_submit_button("Guardar datos del cliente", type="primary"):
                    if not e_nombre.strip():
                        st.error("El nombre es obligatorio.")
                    else:
                        db.actualizar_cliente(cli["id"], e_nombre.strip(), limpiar_wp(e_wp),
                                              e_email.strip(), e_dir.strip())
                        st.success("Datos del cliente guardados.")

            ops = db.operaciones_de_cliente(cli["id"])
            _historial_cliente(cli, ops)
            if not ops:
                st.info("Este cliente todavía no tiene operaciones.")
            else:
                st.markdown("**Editar cada operación**")
            for op in ops:
                etiqueta = "Venta" if op["tipo"] == "venta" else "Reparación"
                if op.get("estado"):
                    etiqueta += f" · {taller.etiqueta_estado(op['estado'])}"
                with st.expander(md(f"#{op['id']} · {etiqueta} · {ver_fecha(op['fecha'])} · {pesos(op['monto_ars'])}")):
                    if op.get("estado"):
                        st.caption(md(f"Equipo: {op.get('equipo') or 'sin cargar'} · el estado se cambia en "
                                      f"**🔧 Taller**"))
                    with st.form(f"form_op_{op['id']}"):
                        f_fecha = st.date_input("Fecha de la visita o compra",
                                                value=date.fromisoformat(op["fecha"]),
                                                format="DD/MM/YYYY", key=f"fop_{op['id']}")
                        f_desc = st.text_area("Descripción", value=op["descripcion"] or "",
                                              key=f"fdesc_{op['id']}")
                        if st.form_submit_button("Guardar fecha y descripción"):
                            db.actualizar_operacion(op["id"], f_fecha, f_desc.strip())
                            st.success("Operación actualizada.")
                    _botones_whatsapp(cli["telefono_wp"], mensajes_operacion(cli["nombre"], op),
                                      f"op_wp_{op['id']}")

            st.markdown("---")
            st.markdown("**Eliminar cliente**")
            n_ops = len(ops)
            if n_ops:
                st.warning(f"Este cliente tiene {n_ops} operación(es) cargada(s). Si lo eliminás, "
                           "también se borran esas operaciones con sus montos y pagos.")
            confirmar = st.checkbox("Entiendo que esta acción no se puede deshacer",
                                    key=f"conf_del_{cli['id']}")
            if st.button("🗑️ Eliminar cliente", disabled=not confirmar, key=f"del_{cli['id']}"):
                db.eliminar_cliente(cli["id"])
                st.session_state["aviso_eliminado"] = f"Cliente eliminado: {cli['nombre']}."
                st.rerun()
            st.caption("Antes de borrar se guarda una copia de los datos del cliente en la base (tabla clientes_eliminados).")


    # ---- Cliente nuevo ----
    with tab_nuevo:
        with st.form("form_cliente", clear_on_submit=True):
            nombre = st.text_input("Nombre y apellido *")
            c1, c2 = st.columns(2)
            wp = c1.text_input("WhatsApp (con código de área, ej: 5492915123456)")
            email = c2.text_input("Email")
            direccion = st.text_input("Dirección")
            if st.form_submit_button("Guardar cliente", type="primary"):
                if not nombre.strip():
                    st.error("El nombre es obligatorio.")
                else:
                    db.agregar_cliente(nombre.strip(), limpiar_wp(wp), email, direccion)
                    st.success("Cliente guardado.")

    # ---- Registrar operación ----
    with tab_op:
        aviso = st.session_state.pop("aviso_operacion", None)
        if aviso:
            st.success(md(aviso[0]))
            if aviso[1]:
                st.warning(md(aviso[1]))
            with st.container(horizontal=True):
                if len(aviso) > 2 and aviso[2] and whatsapp.numero_wp(aviso[2][0]):
                    whatsapp.boton("📲 Mandarle el detalle por WhatsApp", aviso[2][0], aviso[2][1],
                                   key="op_wp_confirmar")
                orden = db.obtener_orden(aviso[3]) if len(aviso) > 3 and aviso[3] else None
                if orden:
                    st.download_button("📄 Comprobante de ingreso (PDF)", data=lambda o=orden: taller.generar_comprobante(o), on_click="ignore",
                                       file_name=f"orden_{orden['id']}.pdf", mime="application/pdf",
                                       key="op_pdf_confirmar")
                    taller._boton_etiqueta(orden, "op_eti_confirmar")
        clientes = db.listar_clientes()
        if not clientes:
            st.info("Primero cargá un cliente.")
        else:
            # Al guardar se cambia este número: todos los campos vuelven a quedar vacíos
            # (así un segundo clic no registra la misma operación dos veces)
            v = st.session_state.setdefault("op_version", 0)
            opciones = {f"{c['nombre']} ({c['telefono_wp'] or 'sin WhatsApp'})": c for c in clientes}
            tipo_txt = st.radio("¿Qué trae el cliente?",
                                ["Compra de producto", "Reparación / servicio técnico"],
                                horizontal=True, key=f"op_tipo_{v}")
            tipo = "venta" if tipo_txt.startswith("Compra") else "reparacion"
            cliente_sel = st.selectbox("Cliente", list(opciones.keys()), key=f"op_cliente_{v}")
            fecha = st.date_input("Fecha de visita o compra", value=date.today(), format="DD/MM/YYYY",
                                  key=f"op_fecha_{v}")

            if tipo == "venta":
                nombres = _etiquetas_productos(db.listar_productos())
                _escanear_para_vender(nombres, v)
                def _con_stock(nom):
                    stock = nombres[nom]["stock"]
                    return nom if stock is None else f"{nom} · {'sin stock' if stock <= 0 else f'stock {stock}'}"
                elegidos = st.multiselect("Productos vendidos", list(nombres.keys()), key=f"op_prod_{v}",
                                          format_func=_con_stock)
                items = []
                for nom in elegidos:
                    p = nombres[nom]
                    cant = st.number_input(f"Cantidad de {nom}", min_value=1, value=1, step=1,
                                           key=f"cant_{p['id']}_{v}")
                    if p["stock"] is not None and cant > p["stock"]:
                        st.warning(f"Solo hay {p['stock']} en stock de {nom}. Al guardar, el stock queda en 0.")
                    items.append({"producto_id": p["id"], "descripcion": p["descripcion"],
                                  "cantidad": int(cant),
                                  "precio_ars": p["precio_ars"], "precio_usd": p["precio_usd"]})
                total_ars = sum(i["precio_ars"] * i["cantidad"] for i in items)
                total_usd = sum(i["precio_usd"] * i["cantidad"] for i in items)
                descripcion = ""
                st.write(md(f"**Total:** {pesos(total_ars)} · {dolares(total_usd)}"))
            else:
                items = []
                descripcion = st.text_area("Descripción del problema / trabajo a realizar",
                                           key=f"op_desc_{v}")
                datos_equipo = taller.campos_equipo(f"op_eq_{v}")
                c1, c2 = st.columns(2)
                total_ars = c1.number_input("Precio del servicio (ARS, si ya lo sabés)", min_value=0.0, step=100.0,
                                            key=f"op_ars_{v}")
                total_usd = c2.number_input("Precio del servicio (USD)", min_value=0.0, step=1.0,
                                            key=f"op_usd_{v}")

            st.markdown("**Pago recibido en el momento**")
            c1, c2, c3 = st.columns([1, 1, 1.4])
            pago_ars = c1.number_input("Pagado en ARS", min_value=0.0, step=100.0, key=f"pa_op_{v}")
            pago_usd = c2.number_input("Pagado en USD", min_value=0.0, step=1.0, key=f"pu_op_{v}")
            medio_op = c3.radio("Medio de pago", list(db.MEDIOS), format_func=db.MEDIOS.get, horizontal=True,
                                key=f"medio_op_{v}")

            if st.button("Guardar operación", type="primary", key=f"op_guardar_{v}"):
                if tipo == "venta" and not items:
                    st.error("Elegí al menos un producto vendido.")
                elif tipo == "reparacion" and not descripcion.strip() and total_ars <= 0 and total_usd <= 0:
                    st.error("Escribí qué trabajo se hace o cargá el precio del servicio.")
                else:
                    cliente = opciones[cliente_sel]
                    op_id = db.registrar_operacion(
                        tipo, cliente["id"], fecha, descripcion.strip() or None,
                        total_ars, total_usd, min(pago_ars, total_ars), min(pago_usd, total_usd),
                        items=items, equipo=datos_equipo if tipo == "reparacion" else None, medio=medio_op,
                    )
                    saldo_ars = total_ars - min(pago_ars, total_ars)
                    saldo_usd = total_usd - min(pago_usd, total_usd)
                    deuda = ""
                    if saldo_ars > 0 or saldo_usd > 0:
                        deuda = f"Queda debiendo: {pesos(saldo_ars)} · {dolares(saldo_usd)}"
                    n = whatsapp.primer_nombre(cliente["nombre"])
                    total_txt = _monto_texto(total_ars, total_usd)
                    pendiente = (f" Queda un saldo de {_monto_texto(saldo_ars, saldo_usd)}."
                                 if saldo_ars > 0.005 or saldo_usd > 0.005 else "")
                    if tipo == "venta":
                        productos = whatsapp.lista([f"{i['cantidad']} {i['descripcion']}" if i["cantidad"] > 1
                                              else i["descripcion"] for i in items])
                        detalle = (f"¡Hola {n}! Gracias por tu compra en AsTech 😊 Te paso el detalle: {productos}. "
                                   f"Total: {total_txt}.{pendiente}")
                    else:
                        trabajo = f" para: {_resumir(descripcion)}" if descripcion.strip() else ""
                        precio = f" El presupuesto es de {total_txt}." if total_ars > 0 or total_usd > 0 else ""
                        eq = datos_equipo["equipo"] or "tu equipo"
                        detalle = (f"¡Hola {n}! Te confirmo que recibimos {eq} en AsTech (orden N° {op_id})"
                                   f"{trabajo}.{precio}{pendiente} Te aviso apenas esté listo. ¡Gracias!")
                    st.session_state["aviso_operacion"] = (
                        f"{'Venta' if tipo == 'venta' else f'Reparación (orden N° {op_id})'} registrada a "
                        f"{cliente['nombre']}." + (" Ya está en el Taller como Recibido." if tipo != "venta" else ""),
                        deuda, (cliente["telefono_wp"], detalle), op_id if tipo != "venta" else None)
                    st.session_state["op_version"] = v + 1
                    st.rerun()

    # ---- Pagos de deudas ----
    with tab_pago:
        aviso = st.session_state.pop("aviso_pago", None)
        if aviso:
            st.success(md(aviso[0]))
            if aviso[1]:
                st.info(md(aviso[1]))
        df = db.listar_operaciones()
        pendientes = df[(df["deuda_ars"] > 0.005) | (df["deuda_usd"] > 0.005)] if not df.empty else df
        if pendientes.empty:
            st.info("No hay operaciones con deuda.")
        else:
            deudas = {
                f"#{r.id} · {ver_fecha(r.fecha)} · {r.cliente} · debe {pesos(r.deuda_ars)} / {dolares(r.deuda_usd)}": r
                for r in pendientes.itertuples()
            }
            op_sel = st.selectbox("Operación", list(deudas.keys()))
            op = deudas[op_sel]
            recordatorio = [m for m in mensajes_operacion(op.cliente, op._asdict()) if "pago" in m[0]]
            _botones_whatsapp(op.telefono_wp, recordatorio, f"pago_wp_{op.id}")
            with st.form("form_pago", clear_on_submit=True):
                c1, c2 = st.columns(2)
                p_ars = c1.number_input("Pago en ARS", min_value=0.0, step=100.0, key="pa_pago")
                p_usd = c2.number_input("Pago en USD", min_value=0.0, step=1.0, key="pu_pago")
                medio_pago = st.radio("Medio de pago", list(db.MEDIOS), format_func=db.MEDIOS.get, horizontal=True,
                                      key="medio_pago")
                registrar = st.form_submit_button("Registrar pago", type="primary")
            if registrar:
                if p_ars <= 0 and p_usd <= 0:
                    st.error("Ingresá un monto en pesos o en dólares.")
                else:
                    ap_ars, ap_usd = db.registrar_pago(int(op.id), p_ars, p_usd, medio_pago)
                    sobra_ars, sobra_usd = p_ars - ap_ars, p_usd - ap_usd
                    vuelto = ""
                    if sobra_ars > 0.005 or sobra_usd > 0.005:
                        vuelto = (f"El pago superaba la deuda: se registró solo lo que debía. "
                                  f"Sobran {pesos(sobra_ars)} · {dolares(sobra_usd)} (vuelto).")
                    st.session_state["aviso_pago"] = (
                        f"Pago registrado a {op.cliente}: {pesos(ap_ars)} · {dolares(ap_usd)}.", vuelto)
                    st.rerun()

# =====================================================================
# 3. ESTADÍSTICAS
# =====================================================================
def _estadisticas():
    st.title("Estadísticas")
    vista = st.radio("Período", ["Diario", "Mensual"], horizontal=True)

    if vista == "Diario":
        dia = st.date_input("Día", value=date.today(), format="DD/MM/YYYY")
        desde, hasta = dia, dia
    else:
        hoy = date.today()
        c1, c2 = st.columns(2)
        anio = c1.number_input("Año", min_value=2020, max_value=2100, value=hoy.year, step=1)
        mes = c2.selectbox("Mes", list(range(1, 13)), index=hoy.month - 1,
                           format_func=lambda m: f"{m:02d}")
        desde = date(int(anio), int(mes), 1)
        hasta = (date(int(anio) + (mes == 12), (mes % 12) + 1, 1) - timedelta(days=1))

    if vista == "Mensual":
        st.download_button("📄 Reporte del mes (PDF)", data=lambda a=desde.year, m=desde.month: reporte.generar(a, m), on_click="ignore",
                           file_name=f"astech_reporte_{desde:%Y_%m}.pdf", mime="application/pdf",
                           key=f"reporte_{desde:%Y_%m}")

    ops = db.listar_operaciones(desde, hasta)
    ventas = ops[ops["tipo"] == "venta"] if not ops.empty else ops
    reparaciones = ops[ops["tipo"] == "reparacion"] if not ops.empty else ops
    deudores = db.clientes_deudores()
    if not ops.empty:
        ops_deuda = ops[(ops["deuda_ars"] > 0.005) | (ops["deuda_usd"] > 0.005)]
        clientes_con_deuda = ops_deuda["cliente"].nunique()
    else:
        clientes_con_deuda = 0

    st.subheader("Resumen del período")
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Ventas", len(ventas))
    m2.metric("Reparaciones", len(reparaciones))
    m3.metric("Clientes distintos", ops["cliente"].nunique() if not ops.empty else 0)
    m4.metric("Clientes deudores (período)", clientes_con_deuda)

    m5, m6 = st.columns(2)
    m5.metric("Facturado ARS", pesos(ops['monto_ars'].sum() if not ops.empty else 0))
    m6.metric("Facturado USD", dolares(ops['monto_usd'].sum() if not ops.empty else 0))

    st.subheader("Clientes deudores (total, todas las fechas)")
    if deudores.empty:
        st.success("No hay clientes con deuda pendiente. 🎉")
    else:
        _mostrar_tabla(deudores, {
            "cliente": "Cliente", "telefono_wp": "WhatsApp",
            "operaciones_pendientes": "Operaciones pendientes",
            "deuda_ars": "Debe ARS", "deuda_usd": "Debe USD"})
        with st.expander("📲 Recordar pagos por WhatsApp"):
            for n, r in enumerate(deudores.itertuples()):
                c1, c2 = st.columns([3, 1.3], vertical_alignment="center")
                saldo = _monto_texto(r.deuda_ars, r.deuda_usd)
                c1.markdown(md(f"**{r.cliente}** debe {saldo}"))
                mensaje = (f"¡Hola {whatsapp.primer_nombre(r.cliente)}! ¿Cómo estás? Te escribo de AsTech para "
                           f"recordarte el saldo pendiente: {saldo}. Cuando puedas, avisame. ¡Gracias!")
                whatsapp.boton("📲 Recordar el pago", r.telefono_wp, mensaje, key=f"est_wp_{n}", contenedor=c2,
                         ancho="stretch")

    st.subheader("Detalle de operaciones del período")
    if ops.empty:
        st.info("No hubo operaciones en este período.")
    else:
        _mostrar_tabla(ops, {
            "id": "N°", "tipo": "Tipo", "fecha": "Fecha", "cliente": "Cliente",
            "descripcion": "Descripción", "monto_ars": "Monto ARS", "monto_usd": "Monto USD",
            "pagado_ars": "Pagado ARS", "pagado_usd": "Pagado USD",
            "deuda_ars": "Debe ARS", "deuda_usd": "Debe USD", "telefono_wp": "WhatsApp"})

# =====================================================================
# 4. PRESUPUESTOS
# =====================================================================
def _presupuestos():
    st.title("Presupuesto en PDF")
    st.caption("Armá el presupuesto, descargalo y mandalo por WhatsApp.")

    clientes = db.listar_clientes()
    opciones = {f"{c['nombre']} ({c['telefono_wp'] or 'sin WhatsApp'})": c for c in clientes}
    if opciones:
        cliente_sel = st.selectbox("Cliente", ["(sin cliente cargado)"] + list(opciones.keys()))
        cliente = opciones.get(cliente_sel, {"nombre": "Consumidor final", "telefono_wp": ""})
    else:
        st.info("No hay clientes cargados. Podés hacer el presupuesto a nombre de un nombre libre:")
        cliente = {"nombre": st.text_input("Nombre del cliente"), "telefono_wp": st.text_input("WhatsApp")}

    st.subheader("Productos")
    nombres = _etiquetas_productos(db.listar_productos())
    elegidos = st.multiselect("Productos", list(nombres.keys()))
    items = []
    for nom in elegidos:
        p = nombres[nom]
        c1, c2, c3, c4 = st.columns([4, 1, 2, 2])
        c1.write(nom)
        cant = c2.number_input("Cant.", min_value=1, value=1, step=1, key=f"pres_cant_{p['id']}")
        precio_ars = c3.number_input("Precio ARS", min_value=0.0, value=float(p["precio_ars"]),
                                     step=100.0, key=f"pres_pa_{p['id']}")
        precio_usd = c4.number_input("Precio USD", min_value=0.0, value=float(p["precio_usd"]),
                                     step=1.0, key=f"pres_pu_{p['id']}")
        items.append({"descripcion": p["descripcion"], "cantidad": int(cant), "precio_ars": precio_ars,
                      "precio_usd": precio_usd, "imagen": p["imagen"]})

    st.subheader("Servicio técnico")
    servicios = []
    cant_serv = st.number_input("Cantidad de servicios a presupuestar", min_value=0, max_value=10, value=0)
    for i in range(int(cant_serv)):
        c1, c2, c3 = st.columns([4, 2, 2])
        desc = c1.text_input("Descripción del servicio", key=f"sv_d_{i}")
        sa = c2.number_input("ARS", min_value=0.0, step=100.0, key=f"sv_a_{i}")
        su = c3.number_input("USD", min_value=0.0, step=1.0, key=f"sv_u_{i}")
        if desc.strip():
            servicios.append({"descripcion": desc.strip(), "precio_ars": sa, "precio_usd": su})

    notas = st.text_area("Observaciones (opcional)", placeholder="Ej: incluye mano de obra, garantía 30 días…")

    if items or servicios:
        pdf = generar_presupuesto(cliente, items, servicios, notas)
        nombre_archivo = f"presupuesto_{cliente['nombre'].replace(' ', '_')}.pdf"
        st.download_button("⬇️ Descargar presupuesto PDF", data=pdf,
                           file_name=nombre_archivo, mime="application/pdf", type="primary")

        mensaje = (f"¡Hola {whatsapp.primer_nombre(cliente['nombre'])}! Te paso el presupuesto de AsTech. "
                   f"Cualquier consulta, avisame.")
        if whatsapp.numero_wp(cliente.get("telefono_wp")):
            whatsapp.boton(f"📲 Mandárselo a {cliente['nombre']} por WhatsApp", cliente.get("telefono_wp"),
                           mensaje, key="pres_wp")
            st.caption("Después de abrirlo, adjuntá el PDF descargado.")
    else:
        st.info("Agregá al menos un producto o un servicio para generar el presupuesto.")


SECCIONES = {
    "📦 Productos": _productos,
    "👤 Clientes y operaciones": _clientes,
    "🔧 Taller": taller.render,
    "💰 Caja": caja.render,
    "📊 Estadísticas": _estadisticas,
    "🧾 Presupuestos": _presupuestos,
}


def render():
    """Punto de entrada del sistema AsTech (se llama desde el panel principal)."""
    db.crear_tablas()
    seccion = ui.menu(list(SECCIONES), key="astech_seccion")
    SECCIONES[seccion]()
