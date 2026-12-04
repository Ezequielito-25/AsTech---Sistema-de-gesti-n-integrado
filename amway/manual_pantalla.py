"""Sección "Manual de productos": las hojas oficiales de cada marca, para estudiar los productos y la marca."""
import base64

import streamlit as st

from amway import manual as mn
from comun.formato import md

POR_VISTA = 6            # hojas por pantalla (dos filas de tres)


def _img(datos, clase="manual-hoja"):
    return (f'<img class="{clase}" alt="" loading="lazy" '
            f'src="data:image/webp;base64,{base64.b64encode(datos).decode()}">')


def _ir(marca, seccion=None, posicion=0):
    """Abre una marca (y opcionalmente una sección y una página)."""
    st.session_state["manual_marca"] = marca
    if seccion is not None:
        st.session_state[f"manual_sec_{marca}"] = seccion
        st.session_state[f"manual_pos_{marca}_{seccion}"] = posicion


def _volver():
    st.session_state["manual_marca"] = None


@st.dialog("Hoja ampliada", width="large")
def _ampliar(pagina_id):
    st.markdown(_img(mn.imagenes((pagina_id,))[pagina_id], "manual-hoja manual-hoja-grande"),
                unsafe_allow_html=True)


# ------------------------------------------------------------------ pantalla principal
def render():
    indice = mn.indice()
    if not indice:
        st.info("Todavía no se cargaron los manuales. Desde la carpeta del sistema ejecutá:  \n"
                "`python herramientas/cargar_manuales.py \"<carpeta con los PDF de Amway>\"`")
        return
    marca = st.session_state.get("manual_marca")
    if marca in mn.POR_CLAVE:
        _ver_marca(mn.POR_CLAVE[marca], indice)
    else:
        _inicio(indice)


def _inicio(indice):
    st.caption("Las hojas oficiales de los catálogos y manuales de cada marca, para estudiar los productos "
               "y aprender sobre Amway. Elegí una marca o buscá un tema.")
    consulta = st.text_input("Buscar", key="manual_buscar", label_visibility="collapsed",
                             placeholder="🔎 Buscar en los manuales (ej.: omega, caspa, vitamina C, protector solar)")
    if consulta.strip():
        _resultados(consulta)
        return

    paginas = {}
    for f in indice:
        paginas[f["marca"]] = paginas.get(f["marca"], 0) + 1
    portadas = mn.portadas()
    marcas = [m for m in mn.MARCAS if m["clave"] in paginas]
    for fila in range(0, len(marcas), 3):
        columnas = st.columns(3)
        for col, m in zip(columnas, marcas[fila:fila + 3]):
            with col, st.container(key=f"manual_tarjeta_{m['clave']}"):
                portada = portadas.get(m["clave"])
                st.markdown(
                    f'<div class="manual-tarjeta" style="--marca:{m["color"]}; --marca-fondo:{m["fondo"]}">'
                    + (_img(portada, "manual-portada") if portada else "")
                    + f'<div class="manual-tarjeta-texto"><div class="manual-marca">{m["nombre"]}</div>'
                      f'<div class="manual-que">{m["que"]}</div>'
                      f'<div class="manual-cuenta">{len(m["secciones"])} '
                      f'{"secciones" if len(m["secciones"]) > 1 else "sección"} · {paginas[m["clave"]]} hojas</div>'
                      f'</div></div>', unsafe_allow_html=True)
                st.button("Abrir", key=f"manual_abrir_{m['clave']}", on_click=_ir, args=(m["clave"],),
                          width="stretch")


def _resultados(consulta):
    resultados = mn.buscar(consulta)
    if not resultados:
        st.info("No encontré esa palabra en los manuales. Probá con otra (por ejemplo, el nombre del producto).")
        return
    st.caption(f"{len(resultados)} hoja{'s' if len(resultados) != 1 else ''} con «{consulta.strip()}»"
               + (" (se muestran las primeras 40)" if len(resultados) >= 40 else ""))
    for r in resultados:
        m = mn.POR_CLAVE.get(r["marca"])
        if not m:
            continue
        with st.container(border=True):
            c1, c2 = st.columns([5, 1], vertical_alignment="center")
            c1.markdown(f'**{m["nombre"]}** · {r["seccion"]} · hoja {r["orden"] + 1}  \n'
                        + md(mn.resaltar(r["fragmento"], consulta)))
            c2.button("Ver", key=f"manual_ver_{r['id']}", width="stretch", on_click=_ir,
                      args=(r["marca"], r["seccion"], r["orden"] // POR_VISTA * POR_VISTA))


# ------------------------------------------------------------------ una marca
def _ver_marca(m, indice):
    st.button("← Todas las marcas", key="manual_volver", on_click=_volver)
    st.markdown(f'<div class="manual-titulo" style="--marca:{m["color"]}; --marca-fondo:{m["fondo"]}">'
                f'<span>{m["nombre"]}</span><small>{m["que"]}</small></div>', unsafe_allow_html=True)

    secciones = [s for s, _, _ in m["secciones"] if any(f["marca"] == m["clave"] and f["seccion"] == s
                                                        for f in indice)]
    clave_sec = f"manual_sec_{m['clave']}"
    if st.session_state.get(clave_sec) not in secciones:
        st.session_state[clave_sec] = secciones[0]
    if len(secciones) > 1:
        seccion = st.pills("Sección", secciones, key=clave_sec, label_visibility="collapsed") or secciones[0]
    else:
        seccion = secciones[0]

    ids = [f["id"] for f in indice if f["marca"] == m["clave"] and f["seccion"] == seccion]
    clave_pos = f"manual_pos_{m['clave']}_{seccion}"
    pos = min(st.session_state.get(clave_pos, 0), (len(ids) - 1) // POR_VISTA * POR_VISTA)
    visibles = ids[pos:pos + POR_VISTA]

    _paginador(clave_pos, pos, len(ids), "arriba")
    with st.spinner("Cargando hojas…"):
        imagenes = mn.imagenes(tuple(visibles))
    for fila in range(0, len(visibles), 3):
        columnas = st.columns(3)
        for col, pid in zip(columnas, visibles[fila:fila + 3]):
            with col:
                st.markdown(_img(imagenes[pid]), unsafe_allow_html=True)
                n = ids.index(pid) + 1
                c1, c2 = st.columns([1, 1], vertical_alignment="center")
                c1.caption(f"Hoja {n} de {len(ids)}")
                if c2.button("🔍 Ampliar", key=f"manual_zoom_{pid}", width="stretch"):
                    _ampliar(pid)
    if len(ids) > POR_VISTA:
        _paginador(clave_pos, pos, len(ids), "abajo")


def _paginador(clave_pos, pos, total, donde):
    if total <= POR_VISTA:
        return
    c1, c2, c3 = st.columns([1, 2, 1], vertical_alignment="center")
    if c1.button("◀ Anterior", key=f"{clave_pos}_ant_{donde}", disabled=pos == 0, width="stretch"):
        st.session_state[clave_pos] = max(0, pos - POR_VISTA)
        st.rerun()
    c2.markdown(f'<div class="manual-paginas">Hojas {pos + 1}–{min(pos + POR_VISTA, total)} de {total}</div>',
                unsafe_allow_html=True)
    if c3.button("Siguiente ▶", key=f"{clave_pos}_sig_{donde}", disabled=pos + POR_VISTA >= total,
                 width="stretch"):
        st.session_state[clave_pos] = pos + POR_VISTA
        st.rerun()
