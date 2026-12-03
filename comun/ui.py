"""Piezas visuales compartidas: logo de cada sistema, pantalla de inicio, barra superior y menú.

Cada sistema tiene su color. Los logos son dibujos SVG propios (cuadrado redondeado con
degradé, como los íconos del iPhone), así no dependen de imágenes externas.
"""
from datetime import datetime
from urllib.parse import quote

import streamlit as st

DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
         "septiembre", "octubre", "noviembre", "diciembre"]

# Dibujo blanco de cada logo, sobre un lienzo de 120 x 120
_MONITOR = ('<rect x="27" y="31" width="66" height="45" rx="8" fill="none" stroke="#fff" stroke-width="6.5"/>'
            '<path d="M60 77v11M45 90h30" stroke="#fff" stroke-width="6.5" stroke-linecap="round"/>'
            '<path d="M53 47l-7 7 7 7M67 47l7 7-7 7" fill="none" stroke="#fff" stroke-width="5" '
            'stroke-linecap="round" stroke-linejoin="round"/>')
_BARRAS = ('<rect x="29" y="63" width="15" height="26" rx="5" fill="#fff"/>'
           '<rect x="52.5" y="48" width="15" height="41" rx="5" fill="#fff"/>'
           '<rect x="76" y="31" width="15" height="58" rx="5" fill="#fff"/>')
_HOJA = ('<path d="M89 29C56 29 31 45 31 72c0 6 2 11 5 16 31 0 53-21 53-59z" fill="#fff"/>'
         '<path d="M38 86c10-16 23-29 39-39" fill="none" stroke="{c1}" stroke-width="4.5" stroke-linecap="round"/>')
_CANDADO = ('<rect x="33" y="54" width="54" height="38" rx="9" fill="#fff"/>'
            '<path d="M44 54V45a16 16 0 0 1 32 0v9" fill="none" stroke="#fff" stroke-width="7"/>'
            '<circle cx="60" cy="72" r="5" fill="{c1}"/>')

SISTEMAS_UI = {
    "astech": {"nombre": "AsTech", "subtitulo": "Tienda y servicio técnico",
               "c1": "#0062E6", "c2": "#33A1FF", "sombra": "rgba(0, 98, 230, .38)", "glifo": _MONITOR},
    "finanzas": {"nombre": "Finanzas", "subtitulo": "Ingresos, gastos y ahorro",
                 "c1": "#4B49C9", "c2": "#8E8CFF", "sombra": "rgba(75, 73, 201, .38)", "glifo": _BARRAS},
    "amway": {"nombre": "Amway", "subtitulo": "Ventas, stock y asociados",
              "c1": "#1E8E3E", "c2": "#4CD964", "sombra": "rgba(30, 142, 62, .38)", "glifo": _HOJA},
}
_LOGIN = {"c1": "#1C1C1E", "c2": "#5A5A60", "sombra": "rgba(0, 0, 0, .28)", "glifo": _CANDADO}


def icono_svg(clave, tam=120):
    """Logo del sistema como SVG (cuadrado redondeado con degradé y dibujo blanco)."""
    s = SISTEMAS_UI.get(clave, _LOGIN)
    gid = f"g_{clave}_{tam}"
    glifo = s["glifo"].replace("{c1}", s["c1"])
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{tam}" height="{tam}" viewBox="0 0 120 120">'
            f'<defs><linearGradient id="{gid}" x1="0" y1="0" x2="0" y2="1">'
            f'<stop offset="0" stop-color="{s["c2"]}"/><stop offset="1" stop-color="{s["c1"]}"/>'
            f'</linearGradient></defs><rect width="120" height="120" rx="27" fill="url(#{gid})"/>{glifo}</svg>')


def _uri(svg):
    return "data:image/svg+xml," + quote(svg)


def aplicar_color(clave):
    """Usa el color del sistema en los botones principales y en el menú."""
    s = SISTEMAS_UI[clave]
    st.markdown(f"<style>:root {{ --acento: {s['c1']}; --acento-2: {s['c2']}; "
                f"--acento-sombra: {s['sombra']}; }}</style>", unsafe_allow_html=True)


def saludo():
    hora = datetime.now().hour
    return "Buen día" if 5 <= hora < 13 else "Buenas tardes" if hora < 20 else "Buenas noches"


def fecha_larga():
    hoy = datetime.now()
    return f"{DIAS[hoy.weekday()]} {hoy.day} de {MESES[hoy.month - 1]}"


# ---------------------------------------------------------------- PANTALLA DE INICIO
def pantalla_inicio(al_elegir, al_salir):
    """Los tres sistemas en el centro, como íconos de iPhone. `al_elegir(clave)` se llama al tocar uno."""
    css = []
    for clave, s in SISTEMAS_UI.items():
        css.append(f"""
        .st-key-app_{clave} button::before {{
            background-image: url("{_uri(icono_svg(clave, 120))}");
            box-shadow: 0 14px 30px {s['sombra']}, 0 3px 8px rgba(0, 0, 0, .08);
        }}""")
    st.markdown(f"<style>{''.join(css)}</style>", unsafe_allow_html=True)

    st.markdown(f"""
        <div class="inicio">
            <div class="inicio-fecha">{fecha_larga()}</div>
            <div class="inicio-saludo">{saludo()}</div>
            <div class="inicio-sub">Elegí con qué querés trabajar</div>
        </div>""", unsafe_allow_html=True)

    with st.container(key="inicio_apps"):
        columnas = st.columns(len(SISTEMAS_UI), gap="medium")
        for col, (clave, s) in zip(columnas, SISTEMAS_UI.items()):
            with col:
                st.button(s["nombre"], key=f"app_{clave}", on_click=al_elegir, args=(clave,),
                          help=s["subtitulo"])
                st.markdown(f"<div class='app-sub'>{s['subtitulo']}</div>", unsafe_allow_html=True)

    with st.container(key="inicio_salir"):
        st.button("Cerrar sesión", key="nav_salir_inicio", on_click=al_salir)


def encabezado_login():
    st.markdown(f"""
        <div class="login-cabecera">
            <div class="login-icono">{icono_svg("login", 76)}</div>
            <div class="login-titulo">Bienvenido</div>
            <div class="login-sub">Ingresá para continuar</div>
        </div>""", unsafe_allow_html=True)


# ---------------------------------------------------------------- DENTRO DE UN SISTEMA
def barra_superior(clave, al_volver, al_salir):
    """Barra flotante arriba: volver al inicio, logo y nombre del sistema, salir."""
    s = SISTEMAS_UI[clave]
    with st.container(key="barra"):
        izq, centro, der = st.columns([1, 2, 1], vertical_alignment="center")
        izq.button("‹  Inicio", key="nav_inicio", on_click=al_volver)
        centro.markdown(f"<div class='marca'>{icono_svg(clave, 34)}<span>{s['nombre']}</span></div>",
                        unsafe_allow_html=True)
        with der:
            st.button("Salir", key="nav_salir", on_click=al_salir)


def _sin_emoji(texto):
    """'📦 Productos' -> 'Productos' (el menú se ve más limpio sin emojis)."""
    partes = texto.split(" ", 1)
    return partes[1] if len(partes) == 2 and not partes[0][:1].isalnum() else texto


def menu(opciones, key):
    """Menú de secciones como control segmentado de iPhone. Recuerda la última sección elegida,
    y si tocás la que ya está elegida no queda ninguna marcada."""
    recordada = f"_{key}_ultima"
    if st.session_state.get(key) not in opciones:
        ultima = st.session_state.get(recordada)
        st.session_state[key] = ultima if ultima in opciones else opciones[0]
    with st.container(key=f"menu_{key}"):
        valor = st.segmented_control("Sección", opciones, key=key, format_func=_sin_emoji,
                                     label_visibility="collapsed")
    st.session_state[recordada] = valor
    return valor
