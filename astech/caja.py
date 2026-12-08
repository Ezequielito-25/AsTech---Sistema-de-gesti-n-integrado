"""Caja del día: todo lo que se cobró en un día (ventas, reparaciones y pagos de deudas), separado por medio
de pago, y el cierre de caja: lo que contaste en efectivo contra lo que da el sistema."""
from datetime import date, timedelta

import pandas as pd
import streamlit as st

from astech import datos as db
from comun.formato import dolares, md, pesos


def _total(pagos, medio=None, moneda="ars"):
    return sum(p[moneda] or 0 for p in pagos if medio is None or p["medio"] == medio)


def render():
    st.title("Caja del día")
    aviso = st.session_state.pop("caja_aviso", None)
    if aviso:
        st.success(md(aviso))
    hoy = date.today()
    c1, c2 = st.columns([1, 2], vertical_alignment="bottom")
    st.session_state.setdefault("caja_dia", hoy)
    dia = c1.date_input("Día", max_value=hoy, format="DD/MM/YYYY", key="caja_dia")
    with c2:
        with st.container(horizontal=True):
            st.button("◀ Día anterior", key="caja_ant", on_click=lambda: st.session_state.update(
                caja_dia=st.session_state.get("caja_dia", hoy) - timedelta(days=1)))
            st.button("Hoy", key="caja_hoy", on_click=lambda: st.session_state.update(caja_dia=hoy))

    pagos = db.pagos_del_dia(dia)
    st.caption("Cuenta los cobros registrados desde que existe la caja (los pagos anteriores no tenían fecha).")

    # ---- Totales por medio de pago
    cols = st.columns(len(db.MEDIOS) + 1)
    for col, (medio, nombre) in zip(cols, db.MEDIOS.items()):
        ars, usd = _total(pagos, medio, "ars"), _total(pagos, medio, "usd")
        col.metric(nombre, pesos(ars), delta=dolares(usd) if usd > 0.005 else None, delta_color="off")
    cols[-1].metric("Total del día", pesos(_total(pagos)),
                    delta=dolares(_total(pagos, moneda="usd")) if _total(pagos, moneda="usd") > 0.005 else None,
                    delta_color="off")

    # ---- Detalle
    if not pagos:
        st.info("No hay cobros registrados este día.")
    else:
        df = pd.DataFrame([{"Hora": p["hora"] or "", "Cliente": p["cliente"] or "", "Detalle": p["detalle"] or "",
                            "Medio": db.MEDIOS.get(p["medio"], p["medio"]), "ARS": p["ars"], "USD": p["usd"]}
                           for p in pagos])
        st.dataframe(df, hide_index=True, width="stretch",
                     column_config={"ARS": st.column_config.NumberColumn(format="localized"),
                                    "USD": st.column_config.NumberColumn(format="localized")})

    # ---- Otros movimientos de efectivo
    movimientos = db.movimientos_caja(dia)
    _movimientos(dia, movimientos)

    # ---- Cierre de caja (solo efectivo: es lo que se puede contar en mano)
    st.subheader("Cierre de caja")
    esperado_ars, esperado_usd = db.efectivo_esperado(pagos, movimientos)
    cierre = db.obtener_cierre(dia)
    cuenta = [f"cobros en efectivo {pesos(_total(pagos, 'efectivo'))}"]
    for tipo, (nombre, signo) in db.MOVIMIENTOS_CAJA.items():
        total = sum(m["ars"] or 0 for m in movimientos if m["tipo"] == tipo)
        if total:
            cuenta.append(f"{'+' if signo > 0 else '−'} {nombre.split(' ', 1)[1].lower()} {pesos(total)}")
    st.caption(md(f"En efectivo tendrías que tener **{pesos(esperado_ars)}**"
                  + (f" y **{dolares(esperado_usd)}**" if abs(esperado_usd) > 0.005 else "")
                  + f" ({' '.join(cuenta)})."))
    if esperado_ars < -0.5 or esperado_usd < -0.005:
        st.warning("Salió más efectivo del que entró: revisá si falta anotar el cambio inicial o algún cobro.")
    if cierre:
        _mostrar_cierre(cierre)
    with st.form(f"form_cierre_{dia}"):
        c1, c2 = st.columns(2)
        contado_ars = c1.number_input("Contaste en pesos", min_value=0.0, step=100.0,
                                      value=float(cierre["contado_ars"]) if cierre else max(float(esperado_ars), 0.0))
        contado_usd = c2.number_input("Contaste en dólares", min_value=0.0, step=1.0,
                                      value=float(cierre["contado_usd"]) if cierre else max(float(esperado_usd), 0.0))
        nota = st.text_input("Nota (opcional)", value=(cierre or {}).get("nota") or "",
                             placeholder="Ej: saqué $10.000 para el proveedor")
        if st.form_submit_button("🔒 Cerrar caja" if not cierre else "🔒 Volver a cerrar con estos números",
                                 type="primary"):
            db.cerrar_caja(dia, esperado_ars, esperado_usd, contado_ars, contado_usd, nota.strip())
            dif = contado_ars - esperado_ars
            st.session_state["caja_aviso"] = ("Caja cerrada: " + ("cierra justo. 👌" if abs(dif) < 0.5 else
                                              f"{'sobran' if dif > 0 else 'faltan'} {pesos(abs(dif))}."))
            st.rerun()


def _mostrar_cierre(c):
    dif_ars = c["contado_ars"] - c["esperado_ars"]
    dif_usd = c["contado_usd"] - c["esperado_usd"]
    partes = []
    for dif, fmt in ((dif_ars, pesos), (dif_usd, dolares)):
        if abs(dif) >= 0.5:
            partes.append(f"{'sobran' if dif > 0 else 'faltan'} {fmt(abs(dif))}")
    texto = (f"Cerrada a las {c['cerrado'][11:16]}: contaste {pesos(c['contado_ars'])}"
             + (f" y {dolares(c['contado_usd'])}" if c["contado_usd"] > 0.005 else "")
             + (f" · {' y '.join(partes)}" if partes else " · cerró justo 👌")
             + (f" · {c['nota']}" if c.get("nota") else ""))
    (st.warning if partes else st.success)(md(texto))


def _movimientos(dia, movimientos):
    st.subheader("Gastos, retiros y cambio")
    with st.form(f"form_mov_caja_{dia}", clear_on_submit=True):
        c1, c2, c3 = st.columns([1.3, 1, 1])
        tipo = c1.selectbox("Movimiento", list(db.MOVIMIENTOS_CAJA), format_func=lambda t: db.MOVIMIENTOS_CAJA[t][0])
        ars = c2.number_input("Pesos", min_value=0.0, step=100.0)
        usd = c3.number_input("Dólares", min_value=0.0, step=1.0)
        detalle = st.text_input("Detalle", placeholder="Ej: pago a proveedor de repuestos")
        if st.form_submit_button("Agregar a la caja"):
            if ars <= 0 and usd <= 0:
                st.error("Poné un monto en pesos o en dólares.")
            else:
                db.agregar_movimiento_caja(dia, tipo, ars, usd, detalle.strip())
                st.session_state["caja_aviso"] = f"{db.MOVIMIENTOS_CAJA[tipo][0]} anotado: {pesos(ars)}" + (
                    f" + {dolares(usd)}" if usd else "") + "."
                st.rerun()
    for m in movimientos:
        nombre, signo = db.MOVIMIENTOS_CAJA[m["tipo"]]
        c1, c2 = st.columns([6, 1], vertical_alignment="center")
        monto = (pesos(m["ars"]) if m["ars"] else "") + (f" {dolares(m['usd'])}" if m["usd"] else "")
        c1.markdown(md(f"{m['hora'] or ''} · {nombre} · **{'+' if signo > 0 else '−'}{monto}**"
                       + (f" · {m['detalle']}" if m["detalle"] else "")))
        if c2.button("🗑️", key=f"mov_del_{m['id']}", help="Borrar este movimiento"):
            db.eliminar_movimiento_caja(m["id"])
            st.rerun()
