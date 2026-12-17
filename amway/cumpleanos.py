"""Cumpleaños de clientes y asociados: se carga el día y el mes en su ficha (el año no hace falta), el inicio
avisa los de la semana y desde Clientes → Cumpleaños se saluda por WhatsApp (con una propuesta, si querés)."""
import calendar
from datetime import date

import streamlit as st

from comun import whatsapp
from comun.db import conectar, una_vez

DIAS_AVISO = 7
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
         "noviembre", "diciembre"]
TABLAS = {"cliente": "amway_clientes", "asociado": "amway_asociados"}

SQL_TODOS = """SELECT 'cliente' AS tipo, id, nombre, telefono, cumple_dia, cumple_mes FROM amway_clientes
               WHERE cumple_mes IS NOT NULL AND cumple_dia IS NOT NULL
               UNION ALL
               SELECT 'asociado', id, nombre, telefono, cumple_dia, cumple_mes FROM amway_asociados
               WHERE cumple_mes IS NOT NULL AND cumple_dia IS NOT NULL"""


@una_vez
def preparar():
    con = conectar()
    for tabla in TABLAS.values():
        con.execute(f"ALTER TABLE {tabla} ADD COLUMN IF NOT EXISTS cumple_dia INTEGER")
        con.execute(f"ALTER TABLE {tabla} ADD COLUMN IF NOT EXISTS cumple_mes INTEGER")
    con.commit()
    con.close()


def guardar(tipo, persona_id, dia, mes):
    preparar()
    if not (dia and mes):
        dia = mes = None
    con = conectar()
    con.execute(f"UPDATE {TABLAS[tipo]} SET cumple_dia = ?, cumple_mes = ? WHERE id = ?", (dia, mes, persona_id))
    con.commit()
    con.close()


def leer(tipo, persona_id):
    preparar()
    con = conectar()
    fila = con.execute(f"SELECT cumple_dia, cumple_mes FROM {TABLAS[tipo]} WHERE id = ?", (persona_id,)).fetchone()
    con.close()
    return (fila["cumple_dia"], fila["cumple_mes"]) if fila else (None, None)


def proximo(dia, mes, hoy):
    """Fecha del próximo cumpleaños (hoy incluido). El 29/2, en años no bisiestos se festeja el 28."""
    def en(anio):
        return date(anio, mes, min(dia, calendar.monthrange(anio, mes)[1]))
    fecha = en(hoy.year)
    return fecha if fecha >= hoy else en(hoy.year + 1)


def filtrar(personas, hoy, dias=DIAS_AVISO):
    """De [{tipo, id, nombre, telefono, cumple_dia, cumple_mes}], los que cumplen en los próximos `dias` días,
    con "fecha" y "en_dias", ordenados por fecha."""
    resultado = []
    for p in personas:
        try:
            fecha = proximo(int(p["cumple_dia"]), int(p["cumple_mes"]), hoy)
        except (TypeError, ValueError):
            continue
        en_dias = (fecha - hoy).days
        if en_dias <= dias:
            resultado.append({**p, "fecha": fecha, "en_dias": en_dias})
    return sorted(resultado, key=lambda p: (p["en_dias"], p["nombre"].lower()))


def proximos(hoy=None, dias=DIAS_AVISO):
    preparar()
    con = conectar()
    filas = [dict(f) for f in con.execute(SQL_TODOS).fetchall()]
    con.close()
    return filtrar(filas, hoy or date.today(), dias)


def cuando(en_dias):
    return "hoy" if en_dias == 0 else "mañana" if en_dias == 1 else f"en {en_dias} días"


def mensajes(p):
    n = whatsapp.primer_nombre(p["nombre"])
    if p["en_dias"] == 0:
        saludo = f"¡Feliz cumpleaños, {n}! 🎂🎉 Que tengas un día hermoso."
    else:
        saludo = f"¡Hola {n}! Se viene tu cumpleaños 🎂 y quería saludarte."
    return [("🎂 Saludar", saludo),
            ("🎁 Saludar y ofrecer un regalo", f"{saludo} Por tu cumple te guardo un 10% de descuento en lo que "
                                              f"quieras de Amway esta semana. ¡Avisame!")]


def campos(clave, dia=None, mes=None):
    """Día y mes del cumpleaños (para los formularios de las fichas). Devuelve (dia, mes) o (None, None)."""
    c1, c2 = st.columns(2)
    m = c1.selectbox("Cumpleaños: mes", [None] + list(range(1, 13)), index=mes or 0, key=f"{clave}_mes",
                     format_func=lambda x: "(sin cargar)" if x is None else MESES[x - 1].capitalize())
    d = c2.selectbox("Día", [None] + list(range(1, 32)), index=dia or 0, key=f"{clave}_dia",
                     format_func=lambda x: "—" if x is None else str(x))
    if m and d and d > calendar.monthrange(2024, m)[1]:
        d = calendar.monthrange(2024, m)[1]
    return (d, m) if (d and m) else (None, None)


def render():
    """Pestaña Clientes → Cumpleaños."""
    lista = proximos(dias=30)
    st.caption("Cargá el cumpleaños en la ficha de cada cliente o asociado (solo día y mes). Acá ves los del "
               f"próximo mes y el inicio te avisa los de los próximos {DIAS_AVISO} días.")
    if not lista:
        st.info("No hay cumpleaños en los próximos 30 días.")
        return
    for p in lista:
        with st.container(border=True):
            st.markdown(f"**{'🎂' if p['en_dias'] == 0 else '🎈'} {p['nombre']}** · "
                        f"{'cliente' if p['tipo'] == 'cliente' else 'asociado'} · cumple **{cuando(p['en_dias'])}** "
                        f"({p['fecha'].day} de {MESES[p['fecha'].month - 1]})")
            if not whatsapp.numero_wp(p["telefono"]):
                st.caption(whatsapp.aviso_sin_numero(p["telefono"]))
                continue
            with st.container(horizontal=True):
                for i, (etiqueta, texto) in enumerate(mensajes(p)):
                    whatsapp.boton(etiqueta, p["telefono"], texto, key=f"cumple_{p['tipo']}_{p['id']}_{i}")
