"""Finanzas personales: ingresos, ahorro primero, gastos y barras de progreso."""
from datetime import date

import pandas as pd
import streamlit as st

from comun.formato import fecha as ver_fecha
from comun.formato import md, pesos
from finanzas import datos as pdb
from finanzas import importar

MESES = ["Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio",
         "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre"]
NOMBRE_CAT = {"Necesidad": "Necesidades", "Deseo": "Deseos", "Ahorro": "Ahorro extra"}


def _money(valor):
    return pesos(valor, 0)


def _col_dia(label):
    return st.column_config.NumberColumn(label, min_value=1, max_value=31, step=1)


def _col_monto(label="Monto ($)"):
    return st.column_config.NumberColumn(label, min_value=0, step=100, format="localized")


ESTILO_ESTADO = {
    "pagado": "background-color: #D4F5DD; color: #1B6E35; font-weight: 600",
    "vencido": "background-color: #FFE0E0; color: #A32020; font-weight: 600",
    "proximo": "background-color: #FFF1CC; color: #8A5A00; font-weight: 600",
    "pendiente": "",
}
DIAS_PROXIMO = 3     # "vence en N días" se marca en amarillo desde estos días antes


def _estado(pagado, dia, anio, mes, hoy):
    """(clave, texto) del estado de un gasto fijo o suscripción."""
    if pagado:
        return "pagado", "✅ Pagado"
    if (anio, mes) < (hoy.year, hoy.month):
        # Meses pasados: sin color (el check es nuevo, los meses viejos nunca se marcaron)
        return "pendiente", "Sin marcar"
    if dia is None or pd.isna(dia):
        return "pendiente", "⏳ Pendiente"
    if (anio, mes) > (hoy.year, hoy.month):
        return "pendiente", "⏳ Pendiente"
    faltan = int(dia) - hoy.day
    if faltan < 0:
        return "vencido", "🔴 Vencido"
    if faltan == 0:
        return "proximo", "⚠️ Vence hoy"
    if faltan <= DIAS_PROXIMO:
        return "proximo", "⚠️ Vence mañana" if faltan == 1 else f"⚠️ Vence en {faltan} días"
    return "pendiente", "⏳ Pendiente"


def _con_estado(df, col_dia, anio, mes, hoy=None):
    """Agrega la columna Estado (solo lectura): verde si ya se pagó, rojo si venció, amarillo si vence pronto.
    Streamlit solo pinta las columnas que no se editan, por eso el check va aparte."""
    hoy = hoy or date.today()
    df = df.copy()
    estados = [_estado(p, d, anio, mes, hoy) for p, d in zip(df["pagado"], df[col_dia])]
    df["estado"] = [texto for _, texto in estados]
    return df.style.apply(lambda col: [ESTILO_ESTADO[clave] for clave, _ in estados], subset=["estado"])


def _cols_pagado():
    return {"pagado": st.column_config.CheckboxColumn("Pagado", default=False),
            "estado": st.column_config.TextColumn("Estado", disabled=True)}


def _barra(gastado, presupuesto, etiqueta, es_meta=False):
    ratio = gastado / presupuesto if presupuesto > 0 else 0.0
    st.progress(min(ratio, 1.0), text=md(f"{etiqueta}: {_money(gastado)} de {_money(presupuesto)} ({ratio:.0%})"))
    if es_meta:
        if ratio >= 1:
            st.success("¡Meta cumplida!")
        else:
            st.info(md(f"Te faltan {_money(presupuesto - gastado)} para la meta"))
    elif presupuesto > 0 and gastado > presupuesto:
        st.error(md(f"Te pasaste por {_money(gastado - presupuesto)}"))
    elif ratio >= 0.8:
        st.warning("Cuidado: ya usaste más del 80%")
    else:
        st.success("Vas bien")


def _pdf_resumen(anio, mes, r, gastos_df):
    """Resumen del mes en PDF: números del mes, fijos y suscripciones con su estado, gastos, cuotas y metas."""
    from comun.reporte_pdf import documento, seccion
    secciones = [seccion("Resumen", [
        ["Concepto", "Monto"],
        ["Ingresos", _money(r["ingresos"])],
        ["Ahorro (primero)", _money(r["ahorro"])],
        ["Gastos fijos", _money(r["fijos"])],
        ["Suscripciones", _money(r["subs"])],
        ["Libre para gastar", _money(r["libre"])],
        ["Gastado en el día a día", _money(r["total_gastado"])],
        ["Me quedó", _money(r["quedo"])],
    ], [3, 2], texto=f"Objetivo: {r['cfg']['objetivo']}" if r["cfg"].get("objetivo") else None)]
    secciones.append(seccion("Reparto de lo libre", [["Categoría", "Presupuesto", "Gastado"]] + [
        [NOMBRE_CAT[c], _money(r["presupuesto"][c]), _money(r["gastado"][c])] for c in pdb.CATEGORIAS], [2, 1.5, 1.5]))

    hoy = date.today()
    for tabla, col_dia, titulo in (("fijos", "vence_dia", "Gastos fijos"), ("suscripciones", "cobra_dia", "Suscripciones")):
        df = pdb.listar_df(tabla, anio, mes)
        filas = [["Concepto", "Día", "Monto", "Estado"]]
        for fila in df.itertuples(index=False):
            dia = getattr(fila, col_dia)
            filas.append([fila[0], "" if pd.isna(dia) else int(dia), _money(fila.monto),
                          _estado(fila.pagado, dia, anio, mes, hoy)[1]])
        secciones.append(seccion(titulo, filas, [3.2, 0.7, 1.4, 1.5]))

    if not gastos_df.empty:
        secciones.append(seccion("Gastos del mes", [["Fecha", "Concepto", "Rubro", "Categoría", "Monto"]] + [
            [f.fecha.strftime("%d/%m/%Y"), f.concepto, f.rubro or "", f.categoria, _money(f.monto)]
            for f in gastos_df.itertuples(index=False)], [1.3, 2.8, 1.8, 1.3, 1.4]))

    cuotas = [c for c in pdb.listar_compras_en_cuotas() if c["cuotas_sin_pagar"]]
    if cuotas:
        secciones.append(seccion("Compras en cuotas (hoy)", [["Compra", "Cuota", "Pagadas", "Falta pagar"]] + [
            [c["descripcion"], _money(c["monto_cuota"]), f"{c['cuotas'] - c['cuotas_sin_pagar']} de {c['cuotas']}",
             _money(c["resta"])] for c in cuotas], [3, 1.3, 1.2, 1.5]))
    metas = pdb.listar_metas()
    if metas:
        secciones.append(seccion("Metas de ahorro (hoy)", [["Meta", "Ahorrado", "Objetivo", "Avance"]] + [
            [m["nombre"], _money(m["ahorrado"]), _money(m["objetivo"]),
             f"{(m['ahorrado'] / m['objetivo'] if m['objetivo'] else 0):.0%}"] for m in metas], [3, 1.5, 1.5, 1]))
    return documento("Resumen mensual", f"{MESES[mes - 1]} {anio}", secciones, "finanzas", "Finanzas personales")


# ---------------------------------------------------------------- PANTALLA MES
def _pantalla_mes(anio, mes):
    cfg = pdb.obtener_config(anio, mes)
    # Al guardar se cambia este número: las tablas se vuelven a armar desde la base, así el Estado
    # (verde, rojo, amarillo) se actualiza con un solo toque de Guardar
    v = st.session_state.setdefault(f"mes_version_{anio}_{mes}", 0)
    aviso = st.session_state.pop(f"mes_aviso_{anio}_{mes}", None)

    with st.form(f"form_mes_{anio}_{mes}"):
        objetivo = st.text_input("🎯 Mi objetivo del mes", value=cfg["objetivo"] or "")
        c1, c2, c3, c4 = st.columns(4)
        ahorro_pct = c1.number_input("% a ahorrar primero", min_value=0, max_value=100,
                                     value=int(round(cfg["ahorro_pct"] * 100)), step=1)
        pct_nec = c2.number_input("% necesidades (de lo libre)", min_value=0, max_value=100,
                                  value=int(round(cfg["pct_necesidades"] * 100)), step=1)
        pct_des = c3.number_input("% deseos (de lo libre)", min_value=0, max_value=100,
                                  value=int(round(cfg["pct_deseos"] * 100)), step=1)
        pct_aho = c4.number_input("% ahorro extra (de lo libre)", min_value=0, max_value=100,
                                  value=int(round(cfg["pct_ahorro_extra"] * 100)), step=1)

        st.subheader("Ingresos")
        ing = st.data_editor(
            pdb.listar_df("ingresos", anio, mes), num_rows="dynamic", hide_index=True,
            key=f"ed_ing_{anio}_{mes}_{v}",
            column_config={"concepto": "Concepto", "dia": _col_dia("Día"), "monto": _col_monto()},
        )
        st.subheader("Gastos fijos")
        fij = st.data_editor(
            _con_estado(pdb.listar_df("fijos", anio, mes), "vence_dia", anio, mes), num_rows="dynamic", hide_index=True,
            key=f"ed_fij_{anio}_{mes}_{v}",
            column_order=["pagado", "estado", "concepto", "vence_dia", "monto"],
            column_config={"concepto": "Concepto", "vence_dia": _col_dia("Vence el día"), "monto": _col_monto(),
                           **_cols_pagado()},
        )
        st.subheader("Suscripciones (aparte)")
        sub = st.data_editor(
            _con_estado(pdb.listar_df("suscripciones", anio, mes), "cobra_dia", anio, mes), num_rows="dynamic", hide_index=True,
            key=f"ed_sub_{anio}_{mes}_{v}",
            column_order=["pagado", "estado", "servicio", "cobra_dia", "monto"],
            column_config={"servicio": "Servicio", "cobra_dia": _col_dia("Cobra el día"), "monto": _col_monto(),
                           **_cols_pagado()},
        )
        guardar = st.form_submit_button("💾 Guardar mes", type="primary")

    if guardar:
        reparto_ok = pct_nec + pct_des + pct_aho == 100
        if not reparto_ok:
            # Se guarda todo lo demás, pero el reparto queda como estaba hasta que sume 100
            pct_nec, pct_des, pct_aho = (round(cfg[k] * 100) for k in
                                         ("pct_necesidades", "pct_deseos", "pct_ahorro_extra"))
        pdb.guardar_config(anio, mes, objetivo.strip() or None, ahorro_pct / 100,
                           pct_nec / 100, pct_des / 100, pct_aho / 100)
        pdb.reemplazar_tabla("ingresos", anio, mes, ing)
        pdb.reemplazar_tabla("fijos", anio, mes, fij)
        pdb.reemplazar_tabla("suscripciones", anio, mes, sub)
        st.session_state[f"mes_aviso_{anio}_{mes}"] = reparto_ok
        st.session_state[f"mes_version_{anio}_{mes}"] = v + 1
        st.rerun()

    if aviso is True:
        st.success("Mes guardado.")
    elif aviso is False:
        st.warning("Se guardó el mes, pero NO el reparto de lo libre: necesidades + deseos + "
                   "ahorro extra tienen que sumar 100%. Corregilos y volvé a guardar.")

    if st.button("📋 Copiar fijos y suscripciones del mes anterior", key=f"copiar_{anio}_{mes}"):
        pdb.copiar_recurrentes(anio, mes)
        st.rerun()

    r = pdb.resumen_mes(anio, mes)
    st.subheader("¿Cuánto me queda?")
    c1, c2, c3 = st.columns(3)
    c1.metric("Ingresos", _money(r["ingresos"]))
    c2.metric("Comprometido", _money(r["comprometido"]), help="Ahorro + fijos + suscripciones")
    c3.metric("Libre para gastar", _money(r["libre"]))
    if r["libre"] < 0:
        st.error("Te estás pasando: revisá fijos o ahorro.")
    else:
        st.success("Vas dentro del presupuesto.")

    st.subheader("Mi mes de un vistazo")
    for etiqueta, valor in [("Ahorro", r["ahorro"]), ("Fijos", r["fijos"]),
                            ("Suscripciones", r["subs"]), ("Libre", max(r["libre"], 0))]:
        ratio = valor / r["ingresos"] if r["ingresos"] else 0.0
        st.progress(min(max(ratio, 0.0), 1.0), text=f"{etiqueta}: {ratio:.0%} de tus ingresos")

    st.subheader("Reparto de lo libre")
    st.table(pd.DataFrame([
        {"Categoría": NOMBRE_CAT[c], "% del libre": f"{pct:.0%}", "Presupuesto": _money(r["presupuesto"][c])}
        for c, pct in [("Necesidad", r["cfg"]["pct_necesidades"]),
                       ("Deseo", r["cfg"]["pct_deseos"]),
                       ("Ahorro", r["cfg"]["pct_ahorro_extra"])]
    ]))

    st.download_button(
        "📄 Descargar resumen del mes (PDF)",
        data=lambda: _pdf_resumen(anio, mes, r, pdb.listar_gastos_df(anio, mes)), on_click="ignore",
        file_name=f"presupuesto_{MESES[mes - 1]}_{anio}.pdf",
        mime="application/pdf",
        key=f"pdf_{anio}_{mes}",
    )


# ---------------------------------------------------------------- PANTALLA DÍA A DÍA
def _pantalla_dia(anio, mes):
    desde, hasta = pdb.rango_mes(anio, mes)
    rubros = pdb.listar_rubros()
    importar.render()
    aviso = st.session_state.pop("fin_dia_aviso", None)
    if aviso:
        st.success(aviso)

    v = st.session_state.get(f"gastos_version_{anio}_{mes}", 0) + st.session_state.get("fin_imp_v", 0)
    with st.form(f"form_gastos_{anio}_{mes}"):
        gastos = st.data_editor(
            pdb.listar_gastos_df(anio, mes), num_rows="dynamic", hide_index=True,
            key=f"ed_gastos_{anio}_{mes}_{v}",
            column_config={
                "fecha": st.column_config.DateColumn("Fecha", min_value=desde, max_value=hasta,
                                                     format="DD/MM/YYYY"),
                "concepto": "Concepto",
                "rubro": st.column_config.SelectboxColumn(
                    "Rubro", options=[r["nombre"] for r in rubros],
                    help="Opcional. Si elegís el rubro y dejás la categoría vacía, se usa la del rubro."),
                "categoria": st.column_config.SelectboxColumn("Categoría", options=pdb.CATEGORIAS),
                "monto": _col_monto(),
            },
        )
        guardar = st.form_submit_button("💾 Guardar gastos", type="primary")

    if guardar:
        omitidos = pdb.reemplazar_gastos(anio, mes, gastos)
        sin_categoria = sum(1 for _, f in gastos.iterrows()
                            if isinstance(f["concepto"], str) and f["concepto"].strip()
                            and f["categoria"] not in pdb.CATEGORIAS and not f.get("rubro"))
        st.session_state[f"gastos_version_{anio}_{mes}"] = st.session_state.get(f"gastos_version_{anio}_{mes}", 0) + 1
        st.session_state["fin_dia_aviso"] = (
            "Gastos guardados."
            + (f" {omitidos} tenían una fecha fuera de {MESES[mes - 1]} y no se guardaron." if omitidos else "")
            + (f" {sin_categoria} no tenían categoría ni rubro y no se guardaron." if sin_categoria else ""))
        st.rerun()

    r = pdb.resumen_mes(anio, mes)
    st.subheader("¿Cómo venís?")
    c1, c2, c3 = st.columns(3)
    for col, cat in zip((c1, c2, c3), pdb.CATEGORIAS):
        with col:
            _barra(r["gastado"][cat], r["presupuesto"][cat], NOMBRE_CAT[cat], es_meta=(cat == "Ahorro"))

    libre_restante = r["libre"] - r["total_gastado"]
    st.metric("Libre restante", _money(libre_restante))
    if libre_restante < 0:
        st.error("Te pasaste del libre del mes.")
    _limites_por_rubro(anio, mes)


def _limites_por_rubro(anio, mes):
    st.subheader("Límites por rubro")
    filas = pdb.gastado_por_rubro(anio, mes)
    con_limite = [f for f in filas if f["limite"]]
    if con_limite:
        cols = st.columns(min(3, len(con_limite)))
        for i, f in enumerate(con_limite):
            with cols[i % len(cols)]:
                _barra(f["gastado"], f["limite"], f["nombre"])
    else:
        st.caption("Ponele un límite por mes a los rubros que quieras controlar (por ejemplo, Comida afuera): "
                   "acá vas a ver cuánto llevás y te aviso en el inicio cuando llegues al 80%.")
    sin_limite = [f for f in filas if not f["limite"] and f["gastado"] > 0]
    if sin_limite:
        st.caption(md("Sin límite: " + " · ".join(f"{f['nombre']} {_money(f['gastado'])}" for f in sin_limite)))

    with st.expander("⚙️ Rubros y límites"):
        st.caption("Los rubros sirven para ver en qué se va la plata y para ponerle un tope por mes. El límite "
                   "vale para todos los meses; dejalo vacío para no controlar ese rubro.")
        df = pd.DataFrame(pdb.listar_rubros(), columns=["nombre", "categoria", "limite"])
        v = st.session_state.get("rubros_version", 0)
        with st.form("form_rubros"):
            editado = st.data_editor(df, num_rows="dynamic", hide_index=True, key=f"ed_rubros_{v}",
                                     column_config={
                                         "nombre": st.column_config.TextColumn("Rubro", required=True),
                                         "categoria": st.column_config.SelectboxColumn(
                                             "Categoría", options=pdb.CATEGORIAS, required=True,
                                             default="Necesidad"),
                                         "limite": _col_monto("Límite por mes ($)")})
            if st.form_submit_button("💾 Guardar rubros"):
                pdb.guardar_rubros(editado)
                st.session_state["rubros_version"] = v + 1
                st.session_state["fin_dia_aviso"] = "Rubros guardados."
                st.rerun()


# ---------------------------------------------------------------- PANTALLA AÑO
def _pantalla_anio(anio):
    meta = st.number_input("Meta de ahorro anual ($)", min_value=0, value=3000000, step=100000,
                           key=f"meta_{anio}")
    filas = []
    resumenes = pdb.resumen_anio(anio)
    for m in range(1, 13):
        r = resumenes[m]
        hay_datos = r["ingresos"] > 0
        quedo_ratio = max(0.0, min(r["quedo"] / r["ingresos"], 1.0)) if hay_datos else None
        filas.append({
            "Mes": MESES[m - 1],
            "Ingresos": r["ingresos"],
            "Ahorro": r["ahorro"],
            "Fijos": r["fijos"],
            "Suscripciones": r["subs"],
            "Día a día": r["total_gastado"],
            "Me quedó": r["quedo"] if hay_datos else None,
            "% que me quedó": quedo_ratio,
        })
    df = pd.DataFrame(filas)

    st.subheader("Meta de ahorro")
    _barra(df["Ahorro"].sum(), meta, "Ahorro del año", es_meta=True)

    st.subheader("Mes a mes")
    st.dataframe(
        df, hide_index=True,
        column_config={
            "Ingresos": _col_monto("Ingresos"), "Ahorro": _col_monto("Ahorro"),
            "Fijos": _col_monto("Fijos"), "Suscripciones": _col_monto("Suscripciones"),
            "Día a día": _col_monto("Día a día"), "Me quedó": _col_monto("Me quedó"),
            "% que me quedó": st.column_config.ProgressColumn(
                "% que me quedó", min_value=0, max_value=1, format="percent"),
        },
    )
    st.subheader("Lo que me quedó por mes")
    st.bar_chart(df.set_index("Mes")[["Me quedó"]].fillna(0))


# ---------------------------------------------------------------- CUOTAS
def _pantalla_cuotas(anio, mes):
    aviso = st.session_state.pop("cuotas_aviso", None)
    if aviso:
        st.success(md(aviso))
    st.caption("Cargá una compra en cuotas una sola vez: cada cuota aparece sola en Gastos fijos del mes que le "
               "toca, con su check de pagado y su aviso de vencimiento.")
    with st.form("form_cuotas", clear_on_submit=True):
        desc = st.text_input("¿Qué compraste?", placeholder="Ej: Heladera (Visa)")
        c1, c2, c3 = st.columns(3)
        monto = c1.number_input("Monto de cada cuota ($)", min_value=0.0, step=1000.0)
        cuotas = c2.number_input("Cantidad de cuotas", min_value=1, max_value=60, value=6, step=1)
        dia = c3.number_input("Vence el día", min_value=1, max_value=31, value=10, step=1)
        c1, c2 = st.columns(2)
        p_anio = c1.number_input("Primera cuota: año", min_value=2020, max_value=2100, value=anio, step=1)
        p_mes = c2.selectbox("Primera cuota: mes", list(range(1, 13)), index=mes - 1,
                             format_func=lambda m: MESES[m - 1])
        if monto and cuotas:
            st.caption(md(f"Total de la compra: {_money(monto * cuotas)}"))
        agregar = st.form_submit_button("➕ Agregar compra en cuotas", type="primary")
    if agregar:
        if not desc.strip() or monto <= 0:
            st.error("Completá qué compraste y el monto de cada cuota.")
        else:
            pdb.agregar_compra_en_cuotas(desc.strip(), float(monto), int(cuotas), int(p_anio), int(p_mes), int(dia))
            ultima = pdb._sumar_meses(int(p_anio), int(p_mes), int(cuotas) - 1)
            st.session_state["cuotas_aviso"] = (
                f"Listo: {int(cuotas)} cuotas de {_money(monto)}, de {MESES[int(p_mes) - 1]} {int(p_anio)} "
                f"a {MESES[ultima[1] - 1]} {ultima[0]}.")
            # Las tablas del mes se vuelven a armar con las cuotas nuevas
            st.session_state[f"mes_version_{anio}_{mes}"] = st.session_state.get(f"mes_version_{anio}_{mes}", 0) + 1
            st.rerun()

    compras = pdb.listar_compras_en_cuotas()
    if not compras:
        st.info("Todavía no cargaste compras en cuotas.")
        return
    activas = [c for c in compras if c["cuotas_sin_pagar"]]
    st.metric("Te falta pagar en cuotas", _money(sum(c["resta"] for c in activas)),
              help="Suma de las cuotas que todavía no marcaste como pagadas")
    for c in compras:
        pagadas = c["cuotas"] - c["cuotas_sin_pagar"]
        ultima_a, ultima_m = divmod(int(c["ultima"]) - 1, 12) if c["ultima"] else (c["primer_anio"], c["primer_mes"] - 1)
        with st.container(border=True):
            c1, c2 = st.columns([3, 1], vertical_alignment="center")
            c1.markdown(md(f"**{c['descripcion']}** · {c['cuotas']} cuotas de {_money(c['monto_cuota'])}"))
            c1.progress(pagadas / c["cuotas"],
                        text=md(f"{pagadas} de {c['cuotas']} pagadas · falta {_money(c['resta'])} · "
                                f"termina en {MESES[ultima_m]} {ultima_a}"))
            if c2.button("🗑️ Eliminar", key=f"cuota_del_{c['id']}",
                         help="Borra las cuotas que todavía no pagaste. Las pagadas quedan en su mes."):
                pdb.eliminar_compra_en_cuotas(c["id"])
                st.session_state["cuotas_aviso"] = f"Se eliminó {c['descripcion']}."
                st.session_state[f"mes_version_{anio}_{mes}"] = st.session_state.get(f"mes_version_{anio}_{mes}", 0) + 1
                st.rerun()


# ---------------------------------------------------------------- METAS DE AHORRO
def _pantalla_metas():
    aviso = st.session_state.pop("metas_aviso", None)
    if aviso:
        st.success(md(aviso))
    metas = pdb.listar_metas()
    if not metas:
        st.info("Todavía no tenés metas. Creá una abajo, por ejemplo: Vacaciones, $1.500.000 para marzo.")
    hoy = date.today()
    for m in metas:
        with st.container(border=True):
            ratio = m["ahorrado"] / m["objetivo"] if m["objetivo"] else 0
            limite = f" · para {ver_fecha(m['fecha_limite'])}" if m["fecha_limite"] else ""
            st.markdown(md(f"**🎯 {m['nombre']}** · {_money(m['ahorrado'])} de {_money(m['objetivo'])}{limite}"))
            st.progress(min(ratio, 1.0), text=f"{ratio:.0%}")
            if ratio >= 1:
                st.success("¡Meta cumplida! 🎉")
            else:
                plan = pdb.por_mes_para_meta(m, hoy)
                if plan:
                    por_mes, meses = plan
                    if meses <= 0:
                        st.warning(md(f"Llegó la fecha y faltan {_money(m['objetivo'] - m['ahorrado'])}."))
                    else:
                        st.caption(md(f"Para llegar tenés que ahorrar {_money(por_mes)} por mes "
                                      f"({meses} {'mes' if meses == 1 else 'meses'})."))
            c1, c2, c3, c4 = st.columns([2, 1, 1, 1], vertical_alignment="bottom")
            monto = c1.number_input("Monto", min_value=0.0, step=1000.0, key=f"meta_monto_{m['id']}")
            if c2.button("➕ Sumar", key=f"meta_sumar_{m['id']}", width="stretch") and monto > 0:
                pdb.sumar_a_meta(m["id"], monto)
                st.session_state["metas_aviso"] = f"Sumaste {_money(monto)} a {m['nombre']}."
                st.rerun()
            if c3.button("➖ Sacar", key=f"meta_sacar_{m['id']}", width="stretch") and monto > 0:
                pdb.sumar_a_meta(m["id"], -monto)
                st.session_state["metas_aviso"] = f"Sacaste {_money(monto)} de {m['nombre']}."
                st.rerun()
            if c4.button("🗑️", key=f"meta_del_{m['id']}", help="Eliminar la meta", width="stretch"):
                pdb.eliminar_meta(m["id"])
                st.session_state["metas_aviso"] = f"Se eliminó la meta {m['nombre']}."
                st.rerun()

    with st.expander("➕ Nueva meta", expanded=not metas):
        with st.form("form_meta", clear_on_submit=True):
            nombre = st.text_input("Nombre", placeholder="Ej: Vacaciones")
            c1, c2, c3 = st.columns(3)
            objetivo = c1.number_input("¿Cuánto querés juntar? ($)", min_value=0.0, step=10000.0)
            ya = c2.number_input("¿Cuánto tenés ya? ($)", min_value=0.0, step=10000.0)
            con_fecha = c3.checkbox("Tiene fecha límite", value=True)
            limite = st.date_input("Fecha límite", value=date(hoy.year + (hoy.month > 9), (hoy.month + 2) % 12 + 1, 1),
                                   format="DD/MM/YYYY")
            if st.form_submit_button("Crear meta", type="primary"):
                if not nombre.strip() or objetivo <= 0:
                    st.error("Poné un nombre y cuánto querés juntar.")
                else:
                    pdb.agregar_meta(nombre.strip(), float(objetivo), limite if con_fecha else None, float(ya))
                    st.session_state["metas_aviso"] = f"Meta creada: {nombre.strip()}."
                    st.rerun()


# ---------------------------------------------------------------- PUNTO DE ENTRADA
def render():
    """Punto de entrada del sistema Finanzas personales (se llama desde el panel principal)."""
    pdb.crear_tablas()
    st.title("Finanzas personales")
    hoy = date.today()
    c1, c2 = st.columns([1, 2])
    anio = int(c1.number_input("Año", min_value=2020, max_value=2100, value=hoy.year, step=1,
                               key="pm_anio"))
    mes = c2.selectbox("Mes", list(range(1, 13)), index=hoy.month - 1,
                       format_func=lambda m: MESES[m - 1], key="pm_mes")

    tab_mes, tab_dia, tab_cuotas, tab_metas, tab_anio = st.tabs(
        ["🗓️ Mes", "💸 Día a día", "💳 Cuotas", "🎯 Metas", "📈 Año"], key="fin_pestana", on_change="rerun")
    with tab_mes:
        _pantalla_mes(anio, mes)
    with tab_dia:
        _pantalla_dia(anio, mes)
    with tab_cuotas:
        _pantalla_cuotas(anio, mes)
    with tab_metas:
        _pantalla_metas()
    with tab_anio:
        _pantalla_anio(anio)
