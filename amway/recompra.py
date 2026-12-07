"""Recordatorio de recompra: a quién conviene volver a ofrecerle un producto porque, según su último pedido,
ya se le está terminando.

Cómo se calcula:
- Cada producto dura cierta cantidad de días (por ejemplo, un suplemento de Nutrición ~30 días).
  Si no se cargó la duración de un producto, se usa la de su categoría (DURACION_CATEGORIA).
  Duración 0 = ese producto no se recompra (no aparece).
- Se toma el último pedido de cada persona para cada producto: se le termina en fecha + duración × cantidad.
- Aparece en la lista desde DIAS_ANTES días antes de que se le termine hasta DIAS_DESPUES días después.
- "Ya lo contacté" la saca de la lista por DIAS_PAUSA días (o hasta que haga un pedido nuevo).
"""
from datetime import date, datetime, timedelta

import pandas as pd
import streamlit as st

from comun import whatsapp
from comun.db import conectar, una_vez
from comun.formato import fecha as ver_fecha
from comun.formato import md

DURACION_CATEGORIA = {"Nutrición": 30, "Cuidado Personal": 45, "Belleza": 60, "Hogar": 60}
DURACION_POR_DEFECTO = 45
DIAS_ANTES = 7
DIAS_DESPUES = 45
DIAS_PAUSA = 14
MIRAR_ATRAS = 365          # solo pedidos del último año

# Último pedido de cada persona para cada producto (con el teléfono actual de su ficha, si tiene).
# Parámetros con nombre: se usa también dentro de la consulta única de los avisos del inicio.
SQL_LINEAS = """
    SELECT DISTINCT ON (l.clave, l.prod_clave)
           l.clave, l.nombre, l.telefono, l.fecha, l.producto, l.cantidad, l.categoria, l.dura_dias
    FROM (
        SELECT p.persona_tipo || ':' || COALESCE(p.persona_id::TEXT, lower(trim(p.nombre))) AS clave,
               COALESCE(c.nombre, a.nombre, p.nombre) AS nombre,
               COALESCE(NULLIF(c.telefono, ''), NULLIF(a.telefono, ''), p.telefono) AS telefono,
               p.fecha, p.id AS pedido_id,
               COALESCE(i.producto_id::TEXT, lower(i.producto)) AS prod_clave,
               COALESCE(pr.nombre, i.producto) AS producto, i.cantidad, pr.categoria, pr.dura_dias
        FROM amway_pedidos p
        JOIN amway_pedido_items i ON i.pedido_id = p.id
        LEFT JOIN amway_productos pr ON pr.id = i.producto_id
        LEFT JOIN amway_clientes c ON p.persona_tipo = 'cliente' AND c.id = p.persona_id
        LEFT JOIN amway_asociados a ON p.persona_tipo = 'asociado' AND a.id = p.persona_id
        WHERE p.fecha >= %(recompra_desde)s
    ) l
    ORDER BY l.clave, l.prod_clave, l.fecha DESC, l.pedido_id DESC
"""
SQL_CONTACTADOS = "SELECT clave, fecha FROM amway_recontactos WHERE fecha >= %(pausa_desde)s"


@una_vez
def crear_tablas():
    con = conectar()
    con.execute("""
        ALTER TABLE amway_productos ADD COLUMN IF NOT EXISTS dura_dias INTEGER;
        -- Cuándo se contactó a cada persona para ofrecerle recompra (la saca de la lista unos días)
        CREATE TABLE IF NOT EXISTS amway_recontactos (
            clave TEXT PRIMARY KEY,
            fecha TEXT NOT NULL
        );
    """)
    con.commit()
    con.close()


def parametros(hoy):
    return {"recompra_desde": (hoy - timedelta(days=MIRAR_ATRAS)).isoformat(),
            "pausa_desde": (hoy - timedelta(days=DIAS_PAUSA)).isoformat()}


def duracion(linea):
    if linea.get("dura_dias") is not None:
        return int(linea["dura_dias"])
    return DURACION_CATEGORIA.get(linea.get("categoria"), DURACION_POR_DEFECTO)


def calcular(lineas, contactados, hoy):
    """Personas para volver a ofrecer, las más urgentes primero:
    [{clave, nombre, telefono, productos: [{producto, fecha, se_termina, faltan}]}]"""
    pausadas = {c["clave"]: c["fecha"] for c in contactados}
    personas = {}
    for l in lineas:
        dias = duracion(l)
        if dias <= 0:
            continue
        comprado = date.fromisoformat(str(l["fecha"])[:10])
        se_termina = comprado + timedelta(days=dias * max(int(l["cantidad"] or 1), 1))
        faltan = (se_termina - hoy).days
        if not -DIAS_DESPUES <= faltan <= DIAS_ANTES:
            continue
        # Contactada hace poco y sin pedidos desde entonces: no se muestra
        pausa = pausadas.get(l["clave"])
        if pausa and pausa[:10] >= comprado.isoformat():
            continue
        p = personas.setdefault(l["clave"], {"clave": l["clave"], "nombre": l["nombre"],
                                             "telefono": l["telefono"], "productos": []})
        p["productos"].append({"producto": l["producto"], "fecha": comprado, "se_termina": se_termina,
                               "faltan": faltan})
    lista = list(personas.values())
    for p in lista:
        p["productos"].sort(key=lambda x: x["faltan"])
    lista.sort(key=lambda p: (p["productos"][0]["faltan"], p["nombre"].lower()))
    return lista


def para_ofrecer(hoy=None):
    hoy = hoy or date.today()
    crear_tablas()
    con = conectar()
    try:
        params = parametros(hoy)
        lineas = [dict(f) for f in con._c.execute(SQL_LINEAS, params).fetchall()]
        contactados = [dict(f) for f in con._c.execute(SQL_CONTACTADOS, params).fetchall()]
    finally:
        con.close()
    return calcular(lineas, contactados, hoy)


def marcar_contactado(clave):
    con = conectar()
    con.execute("""INSERT INTO amway_recontactos (clave, fecha) VALUES (?, ?)
                   ON CONFLICT (clave) DO UPDATE SET fecha = EXCLUDED.fecha""",
                (clave, datetime.now().isoformat(timespec="seconds")))
    con.commit()
    con.close()


def productos_comprados():
    """Productos del catálogo que aparecen en pedidos del último año, con su duración cargada."""
    con = conectar()
    filas = con.execute("""
        SELECT pr.id, pr.nombre, pr.categoria, pr.dura_dias, COUNT(DISTINCT i.pedido_id) AS pedidos
        FROM amway_productos pr
        JOIN amway_pedido_items i ON i.producto_id = pr.id
        JOIN amway_pedidos p ON p.id = i.pedido_id
        WHERE p.fecha >= ?
        GROUP BY pr.id ORDER BY lower(pr.nombre)
    """, ((date.today() - timedelta(days=MIRAR_ATRAS)).isoformat(),)).fetchall()
    con.close()
    return [dict(f) for f in filas]


def guardar_duraciones(cambios):
    """cambios: [(producto_id, dura_dias o None)]"""
    con = conectar()
    con.executemany("UPDATE amway_productos SET dura_dias = ? WHERE id = ?", [(d, pid) for pid, d in cambios])
    con.commit()
    con.close()


# ---------------------------------------------------------------- PANTALLA
def _cuando(faltan):
    if faltan > 1:
        return f"se le termina en {faltan} días"
    if faltan == 1:
        return "se le termina mañana"
    if faltan == 0:
        return "se le termina hoy"
    return f"se le terminó hace {-faltan} días" if faltan < -1 else "se le terminó ayer"


def mensaje(persona):
    n = whatsapp.primer_nombre(persona["nombre"])
    productos = whatsapp.lista([p["producto"] for p in persona["productos"]])
    ya = any(p["faltan"] <= 0 for p in persona["productos"])
    return (f"¡Hola {n}! ¿Cómo estás? 😊 Te escribo porque calculo que "
            f"{'ya se te terminó' if ya else 'se te está por terminar'} {productos}. "
            f"¿Querés que te reserve para reponer? Cualquier cosa, avisame.")


def _contactado(clave, nombre):
    marcar_contactado(clave)
    st.session_state["recompra_aviso"] = f"Listo: {nombre} no aparece por {DIAS_PAUSA} días (o hasta su próximo pedido)."


def render():
    aviso = st.session_state.pop("recompra_aviso", None)
    if aviso:
        st.success(aviso)
    st.caption(f"Clientes y empresarios a los que, según su último pedido, se les termina un producto en los "
               f"próximos {DIAS_ANTES} días o ya se les terminó. Escribiles para que repongan.")
    personas = para_ofrecer()
    if not personas:
        st.info("Por ahora no hay a quién volver a ofrecerle. La lista se arma sola a partir de los pedidos "
                "que registrás en 🧾 Pedidos.")
    for n, p in enumerate(personas):
        with st.container(border=True):
            c1, c2 = st.columns([3, 1.4], vertical_alignment="center")
            urgente = p["productos"][0]["faltan"] <= 0
            c1.markdown(md(f"**{'🔴' if urgente else '🟡'} {p['nombre']}**"))
            for prod in p["productos"]:
                c1.caption(md(f"{prod['producto']} · compró el {ver_fecha(prod['fecha'])} · {_cuando(prod['faltan'])}"))
            with c2:
                whatsapp.boton("📲 Ofrecer por WhatsApp", p["telefono"], mensaje(p), key=f"rec_wp_{n}",
                               ancho="stretch")
                st.button("✓ Ya lo contacté", key=f"rec_ok_{n}", on_click=_contactado,
                          args=(p["clave"], p["nombre"]), width="stretch")
    _duraciones()


def _duraciones():
    with st.expander("⚙️ Cuánto dura cada producto"):
        st.caption("Si no cargás nada, se usa la duración de la categoría: "
                   + ", ".join(f"{c} {d} días" for c, d in DURACION_CATEGORIA.items())
                   + f", otros {DURACION_POR_DEFECTO} días. Poné 0 en un producto que no se recompra.")
        productos = productos_comprados()
        if not productos:
            st.info("Aparecen acá los productos que ya vendiste en algún pedido.")
            return
        df = pd.DataFrame([{"id": p["id"], "Producto": p["nombre"], "Categoría": p["categoria"] or "",
                            "Por categoría": DURACION_CATEGORIA.get(p["categoria"], DURACION_POR_DEFECTO),
                            "Dura (días)": p["dura_dias"]} for p in productos]).set_index("id")
        with st.form("form_duraciones"):
            editado = st.data_editor(
                df, hide_index=True, width="stretch", key="rec_duraciones",
                disabled=["Producto", "Categoría", "Por categoría"],
                column_config={"Dura (días)": st.column_config.NumberColumn(
                    "Dura (días)", min_value=0, max_value=365, step=1,
                    help="Vacío = se usa la duración de la categoría")})
            guardar = st.form_submit_button("💾 Guardar duraciones")
        if guardar:
            def limpio(v):
                return None if v is None or pd.isna(v) else int(v)
            cambios = [(int(i), limpio(editado.at[i, "Dura (días)"])) for i in editado.index
                       if limpio(editado.at[i, "Dura (días)"]) != limpio(df.at[i, "Dura (días)"])]
            if cambios:
                guardar_duraciones(cambios)
                st.session_state["recompra_aviso"] = f"Se guardó la duración de {len(cambios)} producto(s)."
                st.rerun()
            else:
                st.info("No cambiaste ninguna duración.")
