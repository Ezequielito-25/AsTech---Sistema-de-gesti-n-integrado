"""Piezas visuales compartidas: logo de cada sistema, pantalla de inicio, barra superior y menú.

Cada sistema tiene su color. Los logos son dibujos SVG propios (cuadrado redondeado con
degradé, como los íconos del iPhone), así no dependen de imágenes externas.
"""
from datetime import datetime
from urllib.parse import quote

import streamlit as st

from comun import avisos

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
_ESCUDO = ('<path d="M60 26l30 11v22c0 19-13 32-30 38-17-6-30-19-30-38V37z" fill="#fff"/>'
           '<path d="M47 60l9 9 17-18" fill="none" stroke="{c1}" stroke-width="7" stroke-linecap="round" '
           'stroke-linejoin="round"/>')
# Secciones que no van como ícono grande en el inicio (se abren con un botón chico)
SECCIONES_EXTRA = {
    "respaldos": {"nombre": "Respaldos", "subtitulo": "Copias de seguridad",
                  "c1": "#3A3A3C", "c2": "#8E8E93", "sombra": "rgba(58, 58, 60, .32)", "glifo": _ESCUDO},
}
_LOGIN = {"c1": "#1C1C1E", "c2": "#5A5A60", "sombra": "rgba(0, 0, 0, .28)", "glifo": _CANDADO}


def icono_svg(clave, tam=120):
    """Logo del sistema como SVG (cuadrado redondeado con degradé y dibujo blanco)."""
    s = SISTEMAS_UI.get(clave) or SECCIONES_EXTRA.get(clave) or _LOGIN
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
    s = SISTEMAS_UI.get(clave) or SECCIONES_EXTRA[clave]
    st.markdown(f"<style>:root {{ --acento: {s['c1']}; --acento-2: {s['c2']}; "
                f"--acento-sombra: {s['sombra']}; }}</style>", unsafe_allow_html=True)


# Nombre con el que te saluda el sistema
NOMBRE = "Ezequiel"


def saludo(nombre=NOMBRE):
    hora = datetime.now().hour
    texto = "Buen día" if 5 <= hora < 13 else "Buenas tardes" if hora < 20 else "Buenas noches"
    return f"{texto}, {nombre}" if nombre else texto


def fecha_larga():
    hoy = datetime.now()
    return f"{DIAS[hoy.weekday()]} {hoy.day} de {MESES[hoy.month - 1]}"


# ---------------------------------------------------------------- RELOJ DIGITAL
# El reloj corre en el navegador (JavaScript), así avanza cada segundo sin recargar la página.
# Siempre usa la hora de Argentina. Un solo temporizador actualiza todos los relojes, saludos y
# fechas que haya en pantalla (marcados con data-reloj, data-saludo y data-fecha).
_SCRIPT_RELOJ = """
<script>
(function () {
  const TZ = "America/Argentina/Buenos_Aires";
  const formato = new Intl.DateTimeFormat("es-AR", {
    timeZone: TZ, hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false,
    weekday: "long", day: "numeric", month: "long"
  });
  function saludo(h) { return h >= 5 && h < 13 ? "Buen día" : h < 20 ? "Buenas tardes" : "Buenas noches"; }
  function tick() {
    const p = {};
    formato.formatToParts(new Date()).forEach(x => p[x.type] = x.value);
    const h = (+p.hour) % 24;
    const hm = String(h).padStart(2, "0") + ":" + p.minute;
    document.querySelectorAll("[data-reloj]").forEach(el => {
      const a = el.querySelector(".reloj-hm"); if (a) a.textContent = hm;
      const b = el.querySelector(".reloj-s"); if (b) b.textContent = ":" + p.second;
    });
    document.querySelectorAll("[data-saludo]").forEach(el => {
      const n = el.dataset.saludo;
      el.textContent = saludo(h) + (n ? ", " + n : "");
    });
    document.querySelectorAll("[data-fecha]").forEach(el => {
      el.textContent = p.weekday + " " + p.day + " de " + p.month;
    });
  }
  tick();
  if (!window.__relojGestion) { window.__relojGestion = setInterval(tick, 1000); }
})();
</script>
"""


def _reloj(clase, segundos=True):
    ahora = datetime.now()
    seg = f"<span class='reloj-s'>:{ahora:%S}</span>" if segundos else ""
    return f"<div class='{clase}' data-reloj><span class='reloj-hm'>{ahora:%H:%M}</span>{seg}</div>"


def _html_con_reloj(html):
    st.html(html + _SCRIPT_RELOJ, unsafe_allow_javascript=True)


# ---------------------------------------------------------------- PANTALLA DE INICIO
def pantalla_inicio(al_elegir, al_salir, al_respaldos=None):
    """Los tres sistemas en el centro, como íconos de iPhone. `al_elegir(clave)` se llama al tocar uno."""
    css = []
    for clave, s in SISTEMAS_UI.items():
        css.append(f"""
        .st-key-app_{clave} button::before {{
            background-image: url("{_uri(icono_svg(clave, 120))}");
            box-shadow: 0 14px 30px {s['sombra']}, 0 3px 8px rgba(0, 0, 0, .08);
        }}""")
    st.markdown(f"<style>{''.join(css)}</style>", unsafe_allow_html=True)

    _html_con_reloj(f"""
        <div class="inicio">
            <div class="inicio-fecha" data-fecha>{fecha_larga()}</div>
            {_reloj("reloj-grande", segundos=False)}
            <div class="inicio-saludo" data-saludo="{NOMBRE}">{saludo()}</div>
            <div class="inicio-sub">Elegí con qué querés trabajar</div>
        </div>""")

    with st.container(key="inicio_apps"):
        columnas = st.columns(len(SISTEMAS_UI), gap="medium")
        for col, (clave, s) in zip(columnas, SISTEMAS_UI.items()):
            with col:
                st.button(s["nombre"], key=f"app_{clave}", on_click=al_elegir, args=(clave,),
                          help=s["subtitulo"])
                st.markdown(f"<div class='app-sub'>{s['subtitulo']}</div>", unsafe_allow_html=True)

    lugar_avisos = st.container()   # se llena al final: los botones se ven aunque la base tarde

    with st.container(key="inicio_salir", horizontal=True, horizontal_alignment="center"):
        if al_respaldos:
            st.button("🛡️ Respaldos", key="nav_respaldos", on_click=al_respaldos)
        st.button("Cerrar sesión", key="nav_salir_inicio", on_click=al_salir)

    with lugar_avisos:
        avisos.mostrar(SISTEMAS_UI)   # lo pendiente de cada sistema, debajo de su ícono


def encabezado_login():
    """Como la pantalla de bloqueo del iPhone: fecha, hora grande y bienvenida."""
    # El candado va aparte: st.html descarta los dibujos SVG, st.markdown los conserva
    st.markdown(f"<div class='login-icono'>{icono_svg('login', 44)}</div>", unsafe_allow_html=True)
    _html_con_reloj(f"""
        <div class="login-cabecera">
            <div class="inicio-fecha" data-fecha>{fecha_larga()}</div>
            {_reloj("reloj-grande", segundos=False)}
            <div class="login-titulo">Bienvenido, {NOMBRE}</div>
            <div class="login-sub">Ingresá para continuar</div>
        </div>""")


# ---------------------------------------------------------------- DENTRO DE UN SISTEMA
def barra_superior(clave, al_volver, al_salir):
    """Barra flotante arriba: Inicio y el sistema a la izquierda; saludo, reloj y Salir a la derecha."""
    s = SISTEMAS_UI.get(clave) or SECCIONES_EXTRA[clave]
    with st.container(key="barra"):
        c_inicio, c_marca, c_reloj, c_salir = st.columns([0.9, 2.4, 2.4, 0.8], vertical_alignment="center")
        c_inicio.button("‹  Inicio", key="nav_inicio", on_click=al_volver)
        c_marca.markdown(f"<div class='marca'>{icono_svg(clave, 34)}<span>{s['nombre']}</span></div>",
                         unsafe_allow_html=True)
        with c_reloj:
            _html_con_reloj(f"""
                <div class="reloj-barra">
                    <span class="reloj-saludo" data-saludo="{NOMBRE}">{saludo()}</span>
                    {_reloj("reloj-chico")}
                </div>""")
        with c_salir:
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
