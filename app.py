"""Sistema de gestión integrado: pantalla de inicio con los tres sistemas.
Ejecutar con:  streamlit run app.py

    AsTech     → tienda informática y servicio técnico   (carpeta astech/)
    Finanzas   → ingresos, gastos y ahorro               (carpeta finanzas/)
    Amway      → ventas, catálogo y asociados            (carpeta amway/)
"""
import os
import time

import streamlit as st

from amway import pantalla as amway
from astech import pantalla as astech
from comun import auth, autocierre, avisos, db, estilo, pantalla_respaldos, tablas, ui, vigia
from finanzas import pantalla as finanzas

# Hora de Argentina también en la nube (los servidores de Streamlit Cloud usan hora UTC:
# sin esto, después de las 21 h las fechas "de hoy" saldrían con el día siguiente)
os.environ["TZ"] = "America/Argentina/Buenos_Aires"
if hasattr(time, "tzset"):
    time.tzset()

st.set_page_config(page_title="Gestión", page_icon="🗂️", layout="wide", initial_sidebar_state="collapsed")
estilo.aplicar()
tablas.activar()   # tablas con fondo pastel y números con formato argentino
auth.exigir_login()  # nada más se muestra sin ingresar

SISTEMAS = {"astech": astech.render, "finanzas": finanzas.render, "amway": amway.render,
            "respaldos": pantalla_respaldos.render}


def _entrar(clave):
    st.session_state["sistema"] = clave


def _volver_al_inicio():
    st.session_state["sistema"] = None
    avisos.refrescar()   # lo que hiciste en el sistema puede cambiar los avisos del inicio


sistema = st.session_state.get("sistema")
if sistema in SISTEMAS:
    ui.aplicar_color(sistema)
    ui.barra_superior(sistema, al_volver=_volver_al_inicio, al_salir=auth.cerrar_sesion)
    try:
        with vigia.vigilar(f"sistema={sistema} seccion={st.session_state.get(f'{sistema}_seccion')}"):
            SISTEMAS[sistema]()
    except db.SinConexion as e:
        # En la nube los errores salen tapados ("redacted"): este se muestra completo para poder arreglarlo
        st.error(f"No se pudo conectar con la base de datos. Sacale una captura a este mensaje.\n\n`{e}`")
else:
    ui.pantalla_inicio(al_elegir=_entrar, al_salir=auth.cerrar_sesion, al_respaldos=lambda: _entrar("respaldos"))

# Al final: cierra la sesión sola tras 10 minutos sin uso, guardando antes lo que quedó sin guardar
autocierre.vigilar()
