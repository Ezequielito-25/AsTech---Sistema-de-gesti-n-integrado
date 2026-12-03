"""Sistema de gestión integrado: panel de entrada a los tres sistemas.
Ejecutar con:  streamlit run app.py

    🖥️ AsTech               → tienda informática y servicio técnico   (carpeta astech/)
    💰 Finanzas personales  → ingresos, gastos y ahorro               (carpeta finanzas/)
    🌿 Amway                → ventas, catálogo y asociados            (carpeta amway/)
"""
from datetime import date

import streamlit as st

from amway import pantalla as amway
from astech import pantalla as astech
from comun import auth, estilo
from finanzas import pantalla as finanzas

st.set_page_config(page_title="Sistema de gestión", page_icon="🗂️", layout="wide")
auth.exigir_login()  # nada se muestra sin ingresar
estilo.aplicar()

SISTEMAS = {
    "astech": {
        "icono": "🖥️", "nombre": "AsTech",
        "descripcion": "Tienda informática y servicio técnico: productos, clientes, ventas, "
                       "reparaciones, deudas y presupuestos en PDF.",
        "render": astech.render,
    },
    "finanzas": {
        "icono": "💰", "nombre": "Finanzas personales",
        "descripcion": "Tus ingresos y egresos: gastos fijos, suscripciones, gastos del día a día "
                       "y meta de ahorro.",
        "render": finanzas.render,
    },
    "amway": {
        "icono": "🌿", "nombre": "Amway",
        "descripcion": "Ventas del mes, catálogo de productos, asociados de tu equipo "
                       "y resumen anual de puntos.",
        "render": amway.render,
    },
}


def _entrar(clave):
    st.session_state["sistema"] = clave


def _volver_al_panel():
    st.session_state["sistema"] = None


def _panel():
    st.sidebar.title("🗂️ Gestión")
    st.title("¿A qué sistema querés entrar?")
    st.caption(f"Hoy es {date.today():%d/%m/%Y}")
    columnas = st.columns(len(SISTEMAS))
    for col, (clave, s) in zip(columnas, SISTEMAS.items()):
        with col.container(border=True, key=f"tarjeta_{clave}"):
            st.markdown(f"<div class='tarjeta-icono'>{s['icono']}</div>", unsafe_allow_html=True)
            st.subheader(s["nombre"])
            st.write(s["descripcion"])
            st.button(f"Entrar a {s['nombre']}", key=f"entrar_{clave}", type="primary",
                      width="stretch", on_click=_entrar, args=(clave,))


sistema = st.session_state.get("sistema")
if sistema in SISTEMAS:
    s = SISTEMAS[sistema]
    st.sidebar.title(f"{s['icono']} {s['nombre']}")
    st.sidebar.button("← Volver al panel", on_click=_volver_al_panel, width="stretch")
    st.sidebar.markdown("---")
    s["render"]()
    st.sidebar.markdown("---")
    st.sidebar.caption(f"Hoy: {date.today():%d/%m/%Y}")
else:
    _panel()

auth.boton_cerrar_sesion()
