"""Dólar del día (de dolarapi.com, gratis y sin cuenta) y actualización de los precios en pesos de los productos
a partir de su precio en dólares.

Los precios no cambian solos: se muestra primero cómo quedarían y se aplican recién al confirmar.
"""
import json
import math
import urllib.request
from datetime import datetime

import pandas as pd
import streamlit as st

from astech import datos as db
from comun.formato import dolares, md, pesos

URL = "https://dolarapi.com/v1/dolares"
CASAS = {"blue": "Blue", "oficial": "Oficial", "bolsa": "MEP (Bolsa)", "contadoconliqui": "CCL",
         "tarjeta": "Tarjeta", "cripto": "Cripto", "mayorista": "Mayorista"}
REDONDEOS = {1: "Sin redondear", 100: "A $100", 500: "A $500", 1000: "A $1.000"}


@st.cache_data(ttl=1800, show_spinner=False)
def cotizaciones():
    """{casa: {"venta": ..., "compra": ..., "actualizado": datetime}}. None si el servicio no responde."""
    try:
        pedido = urllib.request.Request(URL, headers={"User-Agent": "gestion-astech"})
        with urllib.request.urlopen(pedido, timeout=8) as r:
            datos = json.load(r)
    except Exception:
        return None
    resultado = {}
    for d in datos:
        if d.get("casa") in CASAS and d.get("venta"):
            try:
                actualizado = datetime.fromisoformat(d["fechaActualizacion"].replace("Z", "+00:00")).astimezone()
            except (KeyError, ValueError):
                actualizado = None
            resultado[d["casa"]] = {"venta": float(d["venta"]), "compra": float(d.get("compra") or 0),
                                    "actualizado": actualizado}
    return resultado or None


def casa_elegida():
    return db.leer_config("dolar_casa", "blue")


def dolar_hoy():
    """(casa, venta) del dólar elegido, o (casa, None) si no se pudo consultar."""
    casa = casa_elegida()
    cot = cotizaciones()
    return casa, (cot or {}).get(casa, {}).get("venta")


def redondear(valor, a):
    return math.ceil(valor / a) * a if a > 1 else round(valor, 2)


def precio_en_pesos(precio_usd, cotizacion, ajuste_pct=0.0, redondeo=100):
    return redondear(precio_usd * cotizacion * (1 + ajuste_pct / 100), redondeo)


def barra():
    """Línea con el dólar del día, arriba de Productos."""
    casa, venta = dolar_hoy()
    cot = cotizaciones()
    if venta is None:
        st.caption("💵 No se pudo consultar el dólar ahora (dolarapi.com no respondió).")
        return
    act = cot[casa]["actualizado"]
    cuando = f" · actualizado {act:%d/%m %H:%M}" if act else ""
    otros = " · ".join(f"{CASAS[c]} {pesos(v['venta'])}" for c, v in cot.items() if c != casa and c in ("oficial", "blue", "bolsa"))
    st.caption(md(f"💵 **Dólar {CASAS[casa]} hoy: {pesos(venta)}**{cuando}  ·  {otros}"))


def actualizar_precios():
    """Recalcula los precios en pesos desde el precio en dólares, con vista previa."""
    with st.expander("💵 Actualizar precios en pesos con el dólar del día"):
        cot = cotizaciones()
        if not cot:
            st.warning("No se pudo consultar el dólar ahora. Probá en un rato.")
            return
        casas = [c for c in CASAS if c in cot]
        guardada = casa_elegida()
        c1, c2, c3 = st.columns(3)
        casa = c1.selectbox("Dólar", casas, index=casas.index(guardada) if guardada in casas else 0,
                            format_func=lambda c: f"{CASAS[c]} ({pesos(cot[c]['venta'])})", key="dolar_casa")
        ajuste = c2.number_input("Ajuste (%)", min_value=-50.0, max_value=200.0, step=1.0,
                                 value=float(db.leer_config("dolar_ajuste", 0)), key="dolar_ajuste",
                                 help="Por ejemplo 5 para sumar un 5% sobre el dólar (cobertura). 0 = el dólar tal cual.")
        redondeo = c3.selectbox("Redondeo", list(REDONDEOS), index=list(REDONDEOS).index(int(db.leer_config("dolar_redondeo", 100))),
                                format_func=REDONDEOS.get, key="dolar_redondeo")
        venta = cot[casa]["venta"]
        productos = [p for p in db.listar_productos() if (p["precio_usd"] or 0) > 0]
        if not productos:
            st.info("Ningún producto tiene precio en dólares. Cargale el precio en USD a los productos que quieras "
                    "actualizar con el dólar.")
            return
        filas = []
        for p in productos:
            nuevo = precio_en_pesos(p["precio_usd"], venta, ajuste, redondeo)
            filas.append({"id": p["id"], "Producto": p["descripcion"], "USD": p["precio_usd"],
                          "Pesos ahora": p["precio_ars"], "Pesos nuevo": nuevo,
                          "Cambio": (nuevo / p["precio_ars"] - 1) if p["precio_ars"] else None})
        cambian = [f for f in filas if abs(f["Pesos nuevo"] - (f["Pesos ahora"] or 0)) > 0.005]
        st.caption(md(f"Con el dólar {CASAS[casa]} a {pesos(venta)}"
                      + (f" + {ajuste:g}%" if ajuste else "") + f": cambian **{len(cambian)}** de {len(filas)} productos."))
        st.dataframe(pd.DataFrame(filas).drop(columns="id"), hide_index=True, width="stretch",
                     column_config={"USD": st.column_config.NumberColumn(format="localized"),
                                    "Pesos ahora": st.column_config.NumberColumn(format="localized"),
                                    "Pesos nuevo": st.column_config.NumberColumn(format="localized"),
                                    "Cambio": st.column_config.NumberColumn(format="percent")})
        if st.button(f"✅ Aplicar a {len(cambian)} productos", type="primary", disabled=not cambian,
                     key="dolar_aplicar"):
            db.actualizar_precios_ars([(f["id"], f["Pesos nuevo"]) for f in cambian])
            db.guardar_config("dolar_casa", casa)
            db.guardar_config("dolar_ajuste", ajuste)
            db.guardar_config("dolar_redondeo", redondeo)
            st.session_state["aviso_producto"] = (f"Se actualizaron {len(cambian)} precios con el dólar "
                                                  f"{CASAS[casa]} a {pesos(venta)}.")
            st.rerun()
