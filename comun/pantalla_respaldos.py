"""Sección Respaldos: estado del respaldo automático, respaldo manual, descarga y restauración."""
from datetime import datetime

import pandas as pd
import streamlit as st

from comun import drive
from comun import respaldos as rs


def _tamano(n):
    return f"{n / 1024:,.0f} KB".replace(",", ".") if n < 1024 * 1024 else f"{n / 1024 / 1024:,.1f} MB".replace(".", ",")


def _cuando(d):
    hoy = datetime.now(rs.HORA_AR).date()
    dia = "hoy" if d.date() == hoy else "ayer" if (hoy - d.date()).days == 1 else f"{d:%d/%m/%Y}"
    return f"{dia} a las {d:%H:%M}"


def _tipo(t):
    return {"automatico": "🕒 Automático", "manual": "👤 Manual",
            "antes de restaurar": "↩️ Antes de restaurar", "importado": "📥 Importado de un archivo"}.get(t, t)


def render():
    rs.preparar()
    st.title("Respaldos")
    aviso = st.session_state.pop("aviso_respaldo", None)
    if aviso:
        st.success(aviso)

    # ---- Estado del respaldo automático
    estado = rs.estado_automatico()
    lista = rs.listar()
    ultimo_auto = next((r for r in lista if r["tipo"] == "automatico"), None)
    with st.container(border=True):
        if estado["activo"]:
            st.markdown("### ✅ Respaldo automático activado")
            st.write("Todos los días a las **3:00** (hora de Argentina) se guarda una copia completa de los tres "
                     "sistemas. Lo hace la base de datos sola: no hace falta tener la PC prendida ni el sistema abierto.")
            if ultimo_auto:
                horas = (datetime.now(rs.HORA_AR) - ultimo_auto["creado"]).total_seconds() / 3600
                texto = f"Último respaldo automático: **{_cuando(ultimo_auto['creado'])}**."
                (st.warning if horas > 26 else st.caption)(
                    texto + (" Hace más de un día que no se hace: si Supabase pausó el proyecto por "
                             "inactividad, entrá a supabase.com y tocá «Restore project»." if horas > 26 else ""))
            else:
                st.caption("Todavía no se hizo el primero: va a ser esta noche a las 3:00.")
            if estado["error"]:
                st.warning(f"La última vez falló: {estado['error']}")
        else:
            st.markdown("### ⚠️ El respaldo automático no está activo")
            st.write(estado["error"] or "")
            if st.button("Intentar activarlo", key="resp_activar"):
                error = rs.activar_automatico()
                if error:
                    st.error(f"No se pudo activar: {error}")
                else:
                    st.session_state["aviso_respaldo"] = "Respaldo automático activado."
                    st.rerun()

    _drive()

    c1, c2 = st.columns([1, 2], vertical_alignment="center")
    if c1.button("🛡️ Hacer un respaldo ahora", type="primary", key="resp_ahora"):
        nuevo = rs.hacer_respaldo("manual")
        st.session_state["aviso_respaldo"] = f"Respaldo #{nuevo} guardado."
        st.rerun()
    c2.caption(f"Se guardan los últimos {rs.GUARDAR_AUTOMATICOS} respaldos automáticos y los últimos "
               f"{rs.GUARDAR_OTROS} manuales. Cada tanto conviene descargar uno y guardarlo en tu PC o en Drive.")

    if not lista:
        st.info("Todavía no hay respaldos. Tocá «Hacer un respaldo ahora» para crear el primero.")
        _importar()
        return

    st.subheader("Respaldos guardados")
    st.dataframe(pd.DataFrame([{
        "N°": r["id"], "Fecha y hora": f"{r['creado']:%d/%m/%Y %H:%M}", "Tipo": _tipo(r["tipo"]),
        "Tablas": r["tablas"], "Registros": r["registros"], "Tamaño": _tamano(r["tamano"]),
    } for r in lista]), hide_index=True, width="stretch")

    opciones = {r["id"]: f"#{r['id']} · {r['creado']:%d/%m/%Y %H:%M} · {_tipo(r['tipo'])}" for r in lista}

    # ---- Descargar
    st.subheader("Descargar")
    elegido = st.selectbox("Respaldo", list(opciones), format_func=opciones.get, key="resp_descargar")
    if st.button("Preparar descarga", key="resp_preparar"):
        st.session_state["resp_archivos"] = (elegido, rs.datos(elegido))
    preparado = st.session_state.get("resp_archivos")
    if preparado and preparado[0] == elegido:
        contenido = preparado[1]
        fecha = next(r["creado"] for r in lista if r["id"] == elegido)
        nombre = f"respaldo_{fecha:%Y-%m-%d_%H%M}"
        d1, d2 = st.columns(2)
        d1.download_button("⬇️ Excel (para mirar)", data=rs.a_excel(contenido), file_name=f"{nombre}.xlsx",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                           width="stretch")
        d2.download_button("⬇️ Copia exacta (JSON)", data=rs.a_json(contenido), file_name=f"{nombre}.json",
                           mime="application/json", width="stretch")

    _importar()

    # ---- Restaurar
    with st.expander("↩️ Restaurar un respaldo"):
        st.warning("Restaurar vuelve **todos los datos de los tres sistemas** al momento del respaldo elegido. "
                   "Lo que cargaste después se reemplaza. Antes de hacerlo se guarda solo una copia del estado "
                   "actual («Antes de restaurar»), así que si te equivocás lo podés deshacer.")
        a_restaurar = st.selectbox("Respaldo a restaurar", list(opciones), format_func=opciones.get,
                                   key="resp_restaurar")
        v = st.session_state.setdefault("resp_v", 0)   # cambia después de restaurar: el campo queda vacío
        confirmacion = st.text_input("Para confirmar, escribí RESTAURAR", key=f"resp_confirmar_{v}")
        if st.button("Restaurar este respaldo", key="resp_restaurar_ok",
                     disabled=confirmacion.strip().upper() != "RESTAURAR"):
            copia, registros = rs.restaurar(a_restaurar)
            st.session_state["aviso_respaldo"] = (
                f"Listo: se restauró el respaldo #{a_restaurar} ({registros} registros). "
                f"El estado anterior quedó guardado en el respaldo #{copia}.")
            st.session_state["resp_v"] = v + 1
            st.rerun()


def _drive():
    """Copia fuera de Supabase, en Google Drive."""
    with st.container(border=True):
        if not drive.credenciales():
            st.markdown("### ☁️ Copia en Google Drive: sin configurar")
            st.write("Los respaldos de arriba se guardan dentro de la misma base. Con Google Drive, una vez por "
                     "semana se guarda además una copia en tu Drive: si algo le pasara a Supabase, tus datos siguen ahí.")
            st.caption("Para activarlo hay que autorizar el sistema una sola vez (ver herramientas/autorizar_drive.py).")
            return
        ultima = drive.ultima_subida()
        st.markdown("### ☁️ Copia en Google Drive")
        if ultima:
            dias = (datetime.now(rs.HORA_AR) - ultima["creado"]).days
            texto = (f"Última copia: **{_cuando(ultima['creado'])}** ({ultima['archivo']}, {_tamano(ultima['tamano'])}). "
                     f"Está en la carpeta «{drive.CARPETA}» de tu Drive.")
            (st.warning if dias > drive.DIAS_ENTRE_COPIAS + 2 else st.caption)(
                texto + (" Hace más de una semana que no se sube: revisá la tarea diaria en GitHub (Actions)."
                         if dias > drive.DIAS_ENTRE_COPIAS + 2 else ""))
        else:
            st.caption("Todavía no se subió ninguna copia.")
        st.caption(f"Se sube sola una vez por semana y se guardan las últimas {drive.GUARDAR}.")
        if st.button("☁️ Subir una copia a Drive ahora", key="resp_drive"):
            try:
                with st.spinner("Subiendo a Google Drive…"):
                    r = drive.subir_respaldo("manual")
                st.session_state["aviso_respaldo"] = f"Copia subida a Drive: {r['archivo']} ({_tamano(r['tamano'])})."
                st.rerun()
            except drive.ErrorDrive as e:
                st.error(f"No se pudo subir: {e}")


def _importar():
    """Traer una copia descargada de Drive (o de la PC) para poder restaurarla."""
    with st.expander("📥 Traer una copia desde un archivo (por ejemplo, de Google Drive)"):
        st.caption("Subí un archivo .json.gz (de la carpeta de Drive) o .json (de «Copia exacta»). Queda en la lista "
                   "como respaldo «Importado» y después lo podés restaurar. Subirlo no cambia ningún dato.")
        archivo = st.file_uploader("Archivo de respaldo", type=["gz", "json"], key="resp_archivo")
        if archivo is not None and st.button("Agregar a la lista de respaldos", key="resp_importar"):
            try:
                contenido = drive.leer_archivo(archivo.getvalue())
            except (ValueError, OSError, UnicodeDecodeError) as e:
                st.error(f"No pude leer el archivo: {e}")
                return
            nuevo = rs.importar(contenido)
            st.session_state["aviso_respaldo"] = (f"Archivo agregado como respaldo #{nuevo} "
                                                  f"({sum(len(f) for f in contenido.values())} registros).")
            st.rerun()
