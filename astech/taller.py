"""Taller: las órdenes de reparación con su estado (recibido → diagnóstico → repuesto → reparando → listo →
entregado), el comprobante de ingreso en PDF, los avisos por WhatsApp y las garantías."""
from datetime import date

import pandas as pd
import streamlit as st

from astech import datos as db
from astech.etiqueta import generar_etiqueta, orden_del_codigo
from astech.pdf_orden import generar_comprobante
from comun import escaner, whatsapp
from comun.db import normalizar
from comun.formato import dolares, md, pesos
from comun.formato import fecha as ver_fecha

DIAS_DEMORA = 7        # más de estos días sin cambiar de estado se marca como demorado
DIAS_GARANTIA = 7      # garantías que vencen en estos días: se avisan
ACTIVOS = [k for k in db.ESTADOS if k != "entregado"]


def etiqueta_estado(clave):
    texto, emoji = db.ESTADOS.get(clave, ("Sin estado", "•"))
    return f"{emoji} {texto}"


def _monto(ars, usd):
    partes = [pesos(ars)] if (ars or 0) > 0.005 else []
    if (usd or 0) > 0.005:
        partes.append(dolares(usd))
    return " + ".join(partes)


def _saldo(o):
    return _monto((o["monto_ars"] or 0) - (o["pagado_ars"] or 0), (o["monto_usd"] or 0) - (o["pagado_usd"] or 0))


def _equipo(o):
    return o.get("equipo") or "tu equipo"


def mensajes_orden(o):
    """[(botón, mensaje)] de WhatsApp según el estado de la orden."""
    n = whatsapp.primer_nombre(o["cliente"])
    eq = _equipo(o)
    saldo = _saldo(o)
    num = f"(orden N° {o['id']})"
    estado = o["estado"]
    if estado == "recibido":
        precio = _monto(o["monto_ars"], o["monto_usd"])
        presu = f" El presupuesto es de {precio}." if precio else " Apenas lo revise te paso el presupuesto."
        return [("📲 Confirmar que lo recibí",
                 f"¡Hola {n}! Te confirmo que recibimos {eq} en AsTech {num}.{presu} Te aviso apenas esté listo. "
                 f"¡Gracias!")]
    if estado == "diagnostico":
        return [("📲 Avisar que lo estoy revisando",
                 f"¡Hola {n}! Te escribo de AsTech: ya estamos revisando {eq} {num}. "
                 f"Te aviso el diagnóstico y el presupuesto apenas lo tenga.")]
    if estado == "repuesto":
        return [("📲 Avisar que espero un repuesto",
                 f"¡Hola {n}! Te escribo de AsTech: para terminar {eq} {num} estamos esperando un repuesto. "
                 f"Te aviso apenas llegue. ¡Gracias por la paciencia!")]
    if estado == "reparando":
        precio = _monto(o["monto_ars"], o["monto_usd"])
        presu = f" El presupuesto es de {precio}." if precio else ""
        return [("📲 Avisar que lo estoy reparando",
                 f"¡Hola {n}! Te escribo de AsTech: ya estamos reparando {eq} {num}.{presu} "
                 f"Te aviso cuando esté listo.")]
    if estado == "listo":
        cobro = f" El saldo a abonar es {saldo}." if saldo else ""
        return [("📲 Avisar que está listo",
                 f"¡Hola {n}! 😊 Te escribo de AsTech: {eq} ya está listo {num}.{cobro} "
                 f"Podés pasar a retirarlo cuando quieras.")]
    if estado == "entregado":
        hasta = db.garantia_hasta(o)
        garantia = f" Recordá que tiene garantía hasta el {ver_fecha(hasta)}." if hasta else ""
        mensajes = [("📲 Agradecer y recordar la garantía",
                     f"¡Hola {n}! Gracias por confiar en AsTech 😊{garantia} Cualquier cosa, escribime.")]
        if hasta and 0 <= (hasta - date.today()).days <= DIAS_GARANTIA:
            mensajes.insert(0, ("📲 Avisar que la garantía vence",
                                f"¡Hola {n}! Te escribo de AsTech: la garantía de {eq} {num} vence el "
                                f"{ver_fecha(hasta)}. ¿Anda todo bien? Si notaste algo, traelo antes de esa fecha "
                                f"y lo revisamos sin cargo."))
        return mensajes
    return []


def _boton_comprobante(o, clave):
    st.download_button("📄 Comprobante (PDF)", data=lambda o=o: generar_comprobante(o), on_click="ignore",
                       file_name=f"orden_{o['id']}_{o['cliente'].replace(' ', '_')}.pdf",
                       mime="application/pdf", key=clave)


def _boton_etiqueta(o, clave):
    st.download_button("🏷️ Etiqueta con QR", data=lambda o=o: generar_etiqueta(o), on_click="ignore",
                       file_name=f"etiqueta_orden_{o['id']}.pdf", mime="application/pdf", key=clave,
                       help="Para pegar en el equipo. Imprimila a tamaño real (62 × 40 mm).")


def _botones_wp(o, clave):
    mensajes = mensajes_orden(o)
    if not mensajes:
        return
    if not whatsapp.numero_wp(o["telefono_wp"]):
        st.caption(whatsapp.aviso_sin_numero(o["telefono_wp"]))
        return
    for i, (etiqueta, texto) in enumerate(mensajes):
        whatsapp.boton(etiqueta, o["telefono_wp"], texto, key=f"{clave}_{i}")


def campos_equipo(clave, valores=None):
    """Campos del equipo (se usan al registrar la reparación y al editar la orden)."""
    v = valores or {}
    c1, c2 = st.columns(2)
    equipo = c1.text_input("Equipo (tipo, marca y modelo)", value=v.get("equipo") or "",
                           placeholder="Ej: Notebook Lenovo IdeaPad 3", key=f"{clave}_equipo")
    serie = c2.text_input("N° de serie", value=v.get("numero_serie") or "", key=f"{clave}_serie")
    c1, c2 = st.columns([3, 1])
    accesorios = c1.text_input("Accesorios que deja", value=v.get("accesorios") or "",
                               placeholder="Ej: cargador y funda", key=f"{clave}_acc")
    garantia = c2.number_input("Garantía (días)", min_value=0, max_value=365, step=15,
                               value=int(v["garantia_dias"]) if v.get("garantia_dias") is not None
                               else db.GARANTIA_POR_DEFECTO, key=f"{clave}_gar")
    return {"equipo": equipo.strip(), "numero_serie": serie.strip(), "accesorios": accesorios.strip(),
            "garantia_dias": int(garantia)}


# ---------------------------------------------------------------- EN EL TALLER
def _demora(o, hoy):
    """Texto de alerta si la orden lleva mucho sin moverse, o None."""
    dias = db.dias_en_estado(o, hoy)
    if dias <= DIAS_DEMORA:
        return None
    if o["estado"] == "listo":
        return f"Hace {dias} días que está listo y no lo retiraron"
    return f"Hace {dias} días sin cambios"


def _orden(o, hoy):
    dias = db.dias_en_estado(o, hoy)
    demora = _demora(o, hoy)
    titulo = (f"#{o['id']} · {o['cliente']} · {o.get('equipo') or 'equipo sin cargar'} · "
              f"{etiqueta_estado(o['estado'])} · {'hoy' if dias == 0 else f'{dias} d'}"
              + (" · ⚠️" if demora else ""))
    with st.expander(md(titulo), expanded=st.session_state.get("taller_abierta") == o["id"]):
        if demora:
            st.warning(demora)
        st.markdown(md(f"**Ingresó:** {ver_fecha(o['fecha'])} · **Falla:** {o['descripcion'] or '—'}"))
        saldo = _saldo(o)
        if saldo:
            st.caption(md(f"Debe {saldo} (los pagos se cargan en Clientes y operaciones → Registrar pago)"))

        with st.form(f"form_orden_{o['id']}"):
            estado = st.segmented_control("Estado", list(db.ESTADOS), default=o["estado"],
                                          format_func=etiqueta_estado, key=f"ord_est_{o['id']}")
            diagnostico = st.text_area("Diagnóstico / trabajo realizado", value=o.get("diagnostico") or "",
                                       key=f"ord_diag_{o['id']}")
            c1, c2 = st.columns(2)
            m_ars = c1.number_input("Presupuesto ARS", min_value=0.0, step=1000.0, value=float(o["monto_ars"] or 0),
                                    key=f"ord_ars_{o['id']}")
            m_usd = c2.number_input("Presupuesto USD", min_value=0.0, step=1.0, value=float(o["monto_usd"] or 0),
                                    key=f"ord_usd_{o['id']}")
            eq = campos_equipo(f"ord_{o['id']}", o)
            guardar = st.form_submit_button("💾 Guardar orden", type="primary")
        if guardar:
            estado = estado or o["estado"]
            cambio = db.actualizar_orden(o["id"], estado, eq["equipo"], eq["numero_serie"], eq["accesorios"],
                                         diagnostico.strip(), eq["garantia_dias"], m_ars, m_usd)
            if m_ars < (o["pagado_ars"] or 0) - 0.005 or m_usd < (o["pagado_usd"] or 0) - 0.005:
                aviso_precio = " El presupuesto no puede ser menor a lo que ya pagó: quedó igual a lo pagado."
            else:
                aviso_precio = ""
            st.session_state["taller_aviso"] = (
                f"Orden #{o['id']} guardada"
                + (f": ahora está {etiqueta_estado(estado)}." if cambio else ".") + aviso_precio)
            st.session_state["taller_abierta"] = o["id"]
            st.rerun()

        with st.container(horizontal=True):
            _botones_wp(o, f"ord_wp_{o['id']}")
            _boton_comprobante(o, f"ord_pdf_{o['id']}")
            _boton_etiqueta(o, f"ord_eti_{o['id']}")


def _en_taller():
    ordenes = db.ordenes_en_taller()
    hoy = date.today()
    if not ordenes:
        st.info("No hay equipos en el taller. Las reparaciones nuevas entran acá al registrarlas en "
                "Clientes y operaciones → Registrar compra o reparación.")
        return
    cuenta = {k: sum(o["estado"] == k for o in ordenes) for k in ACTIVOS}
    for col, k in zip(st.columns(len(ACTIVOS)), ACTIVOS):
        col.metric(etiqueta_estado(k), cuenta[k])
    demorados = sum(_demora(o, hoy) is not None for o in ordenes)
    if demorados:
        st.warning(f"⚠️ {demorados} {'equipo lleva' if demorados == 1 else 'equipos llevan'} más de "
                   f"{DIAS_DEMORA} días sin cambios.")

    if st.session_state.get("taller_filtro") is None:
        st.session_state["taller_filtro"] = "Todos"
    filtro = st.segmented_control("Mostrar", ["Todos"] + ACTIVOS, key="taller_filtro",
                                  format_func=lambda k: k if k == "Todos" else etiqueta_estado(k))
    busqueda = st.text_input("🔎 Buscar", placeholder="Cliente, equipo, N° de serie o N° de orden",
                             key="taller_buscar")
    lista = [o for o in ordenes if filtro in (None, "Todos") or o["estado"] == filtro]
    lista = _filtrar(lista, busqueda)
    # Primero lo listo para entregar, después en el orden en que avanza; dentro de cada estado, lo más viejo
    lista.sort(key=lambda o: (o["estado"] != "listo", ACTIVOS.index(o["estado"]), o["fecha"], o["id"]))
    if not lista:
        st.info("No hay órdenes con ese filtro.")
    for o in lista:
        _orden(o, hoy)


def _filtrar(ordenes, texto):
    texto = (texto or "").strip()
    if not texto:
        return ordenes
    buscado = normalizar(texto.lstrip("#"))
    return [o for o in ordenes
            if buscado == str(o["id"])
            or any(buscado in normalizar(o.get(c) or "") for c in ("cliente", "equipo", "numero_serie"))]


# ---------------------------------------------------------------- ENTREGADOS Y GARANTÍAS
def _entregados():
    st.caption("Buscá un equipo para ver si todavía está en garantía.")
    busqueda = st.text_input("🔎 Buscar", placeholder="Cliente, equipo, N° de serie o N° de orden",
                             key="garantia_buscar")
    hoy = date.today()
    por_vencer = st.toggle(f"⏰ Solo garantías que vencen en los próximos {DIAS_GARANTIA} días",
                           key="garantia_por_vencer")
    ordenes = db.garantias_por_vencer(hoy, DIAS_GARANTIA) if por_vencer else db.ordenes_entregadas()
    ordenes = _filtrar(ordenes, busqueda)
    if not ordenes:
        st.info("No hay garantías por vencer." if por_vencer else
                "No hay equipos entregados" + (" con esa búsqueda." if busqueda.strip() else " todavía."))
        return
    filas = []
    for o in ordenes:
        hasta = db.garantia_hasta(o)
        if hasta is None:
            garantia = "Sin garantía"
        elif hasta >= hoy:
            quedan = (hasta - hoy).days
            garantia = f"{'⏰ Vence pronto' if quedan <= DIAS_GARANTIA else '✅ Vigente'} ({quedan} días)"
        else:
            garantia = "Vencida"
        filas.append({"N°": o["id"], "Cliente": o["cliente"], "Equipo": o.get("equipo") or "",
                      "N° de serie": o.get("numero_serie") or "", "Entregado": ver_fecha(o["fecha_entrega"]),
                      "Garantía hasta": ver_fecha(hasta) if hasta else "", "Garantía": garantia})
    st.dataframe(pd.DataFrame(filas), hide_index=True, width="stretch")

    opciones = {f"#{o['id']} · {o['cliente']} · {o.get('equipo') or 'equipo'}": o for o in ordenes}
    elegida = st.selectbox("Ver una orden", list(opciones), key="garantia_orden")
    o = opciones[elegida]
    st.markdown(md(f"**Falla:** {o['descripcion'] or '—'}  \n**Diagnóstico:** {o.get('diagnostico') or '—'}"))
    with st.container(horizontal=True):
        _botones_wp(o, f"gar_wp_{o['id']}")
        _boton_comprobante(o, f"gar_pdf_{o['id']}")
        _boton_etiqueta(o, f"gar_eti_{o['id']}")
    st.button("↩️ Volver a poner en el taller", key=f"gar_volver_{o['id']}", on_click=_volver_al_taller,
              args=(o,), help="Por ejemplo, si lo trajo de nuevo por garantía. Queda como Recibido.")


def _volver_al_taller(o):
    db.actualizar_orden(o["id"], "recibido", o.get("equipo"), o.get("numero_serie"), o.get("accesorios"),
                        o.get("diagnostico"), o.get("garantia_dias"), o["monto_ars"], o["monto_usd"])
    st.session_state["taller_aviso"] = f"La orden #{o['id']} volvió al taller como Recibido."
    st.session_state["taller_pestana"] = "🛠️ En el taller"
    st.session_state["taller_filtro"] = "Todos"
    st.session_state["taller_abierta"] = o["id"]


def abrir_orden_escaneada(codigo):
    """Deja abierta la orden del QR escaneado: en el taller o, si ya se entregó, en garantías."""
    numero = orden_del_codigo(codigo)
    o = db.obtener_orden(numero) if numero else None
    if not o or not o.get("estado"):
        st.session_state["taller_aviso_error"] = (f"El código «{codigo}» no es de una orden del taller."
                                                  if not numero else f"No encontré la orden N° {numero}.")
        return
    if o["estado"] == "entregado":
        st.session_state.update(taller_pestana="🤝 Entregados y garantías", garantia_buscar=f"#{numero}",
                                garantia_por_vencer=False)
    else:
        st.session_state.update(taller_pestana="🛠️ En el taller", taller_filtro="Todos",
                                taller_buscar=f"#{numero}", taller_abierta=numero)
    st.session_state["taller_aviso"] = f"Orden N° {numero} · {o['cliente']} · {etiqueta_estado(o['estado'])}"


def render():
    st.title("Taller")
    error = st.session_state.pop("taller_aviso_error", None)
    if error:
        st.warning(error)
    aviso = st.session_state.pop("taller_aviso", None)
    if aviso:
        st.success(md(aviso))
    codigo = escaner.escanear("taller_scan", "📷 Escanear etiqueta o comprobante",
                              "Apuntá al QR de la etiqueta del equipo (o del comprobante) y sacá la foto.")
    if codigo:
        abrir_orden_escaneada(codigo)
        st.rerun()
    tab_taller, tab_entregados = st.tabs(["🛠️ En el taller", "🤝 Entregados y garantías"],
                                         key="taller_pestana", on_change="rerun")
    with tab_taller:
        _en_taller()
    with tab_entregados:
        _entregados()
