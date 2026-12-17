"""Avisos del día en la pantalla de inicio: lo que necesita tu atención en cada sistema, sin entrar a cada uno.

Todo se calcula con UNA sola consulta a la base (cada ida y vuelta a Supabase tarda), y queda en memoria
hasta que volvés al inicio desde un sistema (ahí pudo cambiar algo y se vuelve a calcular).
Tocar un aviso te lleva directo a la pantalla donde se resuelve.
"""
from datetime import date, timedelta

import streamlit as st

import time

from amway import cumpleanos, recompra
from comun.db import SinConexion, conectar
from comun.formato import dolares, numero, pesos

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
         "septiembre", "octubre", "noviembre", "diciembre"]
DIAS_AGOTADOS = 60          # productos vendidos en los últimos 60 días que se quedaron sin stock
DIAS_DEMORA_TALLER = 7      # equipos más de estos días sin cambiar de estado
DIAS_GARANTIA = 7           # garantías que vencen en estos días
LIMITE_AVISO = 0.8          # rubros con límite: se avisa desde el 80%
DIAS_AVISO_VENCE = 3        # gastos fijos y suscripciones sin pagar que vencen dentro de estos días

_SQL = """
SELECT
  -- AMWAY ------------------------------------------------------------------------------------
  (SELECT COALESCE(SUM(i.precio * i.cantidad), 0) FROM amway_pedidos p
     JOIN amway_pedido_items i ON i.pedido_id = p.id WHERE NOT p.pagado)                  AS aw_deuda,
  (SELECT COUNT(DISTINCT (p.persona_tipo, COALESCE(p.persona_id::TEXT, p.nombre))) FROM amway_pedidos p
     WHERE NOT p.pagado AND EXISTS (SELECT 1 FROM amway_pedido_items i
                                    WHERE i.pedido_id = p.id AND i.precio * i.cantidad > 0))  AS aw_deudores,
  (SELECT COUNT(*) FROM amway_pedidos p WHERE NOT p.entregado AND NOT EXISTS
     (SELECT 1 FROM amway_pedido_items i WHERE i.pedido_id = p.id AND i.a_comprar > 0))    AS aw_listos,
  (SELECT COALESCE(SUM(a_comprar), 0) FROM amway_pedido_items WHERE a_comprar > 0)          AS aw_comprar_unid,
  (SELECT COUNT(DISTINCT producto) FROM amway_pedido_items WHERE a_comprar > 0)              AS aw_comprar_prod,
  (SELECT ARRAY(
     SELECT pr.nombre FROM amway_productos pr
     WHERE EXISTS (SELECT 1 FROM amway_pedido_items i JOIN amway_pedidos p ON p.id = i.pedido_id
                   WHERE i.producto_id = pr.id AND p.fecha >= %(desde_agotados)s)
       AND COALESCE((SELECT SUM(m.cantidad) FROM amway_movimientos m WHERE m.producto_id = pr.id), 0) <= 0
       AND NOT EXISTS (SELECT 1 FROM amway_pedido_items i WHERE i.producto_id = pr.id AND i.a_comprar > 0)
     ORDER BY lower(pr.nombre)))                                                            AS aw_agotados,
  (SELECT meta FROM amway_metas_puntos WHERE anio * 12 + mes <= %(anio)s * 12 + %(mes)s
     ORDER BY anio DESC, mes DESC LIMIT 1)                                                   AS aw_meta_puntos,
  (SELECT COALESCE(SUM(puntos), 0) FROM amway_registros
     WHERE anio = %(anio)s AND mes = %(mes)s)                                                AS aw_puntos_mes,
  (SELECT COALESCE(json_agg(r), '[]'::json) FROM ({recompra_lineas}) r)                     AS aw_recompra_lineas,
  (SELECT COALESCE(json_agg(r), '[]'::json) FROM ({recompra_contactados}) r)                AS aw_recontactos,
  -- ASTECH ------------------------------------------------------------------------------------
  (SELECT COALESCE(SUM(GREATEST(monto_ars - pagado_ars, 0)), 0) FROM operaciones)            AS at_deuda_ars,
  (SELECT COALESCE(SUM(GREATEST(monto_usd - pagado_usd, 0)), 0) FROM operaciones)            AS at_deuda_usd,
  (SELECT COUNT(DISTINCT cliente_id) FROM operaciones
     WHERE monto_ars - pagado_ars > 0.005 OR monto_usd - pagado_usd > 0.005)                 AS at_deudores,
  (SELECT COUNT(*) FROM operaciones WHERE tipo = 'venta' AND fecha >= %(inicio_mes)s)       AS at_ventas_mes,
  (SELECT COUNT(*) FROM operaciones WHERE tipo = 'reparacion' AND fecha >= %(inicio_mes)s)  AS at_reparaciones_mes,
  (SELECT COUNT(*) FROM operaciones WHERE tipo = 'reparacion' AND estado = 'listo')         AS at_listos,
  (SELECT ARRAY(SELECT descripcion FROM productos WHERE stock IS NOT NULL AND stock <= stock_minimo
                ORDER BY stock, lower(descripcion)))                                          AS at_bajo_stock,
  (SELECT COALESCE(SUM(ars), 0) FROM pagos WHERE fecha = %(hoy)s)                          AS at_caja_hoy_ars,
  (SELECT COUNT(*) FROM pagos WHERE fecha = %(hoy)s)                                       AS at_cobros_hoy,
  (SELECT COUNT(*) FROM operaciones WHERE tipo = 'reparacion' AND estado = 'listo'
     AND COALESCE(estado_desde, fecha) < %(hace_demora)s)                                    AS at_listos_viejos,
  (SELECT COUNT(*) FROM operaciones WHERE tipo = 'reparacion' AND estado IS NOT NULL
     AND estado NOT IN ('listo', 'entregado')
     AND COALESCE(estado_desde, fecha) < %(hace_demora)s)                                    AS at_demorados,
  (SELECT COUNT(*) FROM operaciones WHERE tipo = 'reparacion' AND estado IS NOT NULL
     AND estado <> 'entregado')                                                              AS at_en_taller,
  (SELECT COUNT(*) FROM operaciones WHERE tipo = 'reparacion' AND estado = 'entregado'
     AND COALESCE(garantia_dias, 0) > 0 AND fecha_entrega IS NOT NULL
     AND left(fecha_entrega, 10)::date + garantia_dias
         BETWEEN %(hoy)s::date AND %(hoy)s::date + %(dias_garantia)s)                         AS at_garantias,
  -- FINANZAS ----------------------------------------------------------------------------------
  (SELECT row_to_json(m) FROM pres_meses m WHERE anio = %(anio)s AND mes = %(mes)s)          AS fi_config,
  (SELECT COALESCE(SUM(monto), 0) FROM pres_ingresos WHERE anio = %(anio)s AND mes = %(mes)s) AS fi_ingresos,
  (SELECT COALESCE(SUM(monto), 0) FROM pres_fijos WHERE anio = %(anio)s AND mes = %(mes)s)    AS fi_fijos,
  (SELECT COALESCE(SUM(monto), 0) FROM pres_suscripciones
     WHERE anio = %(anio)s AND mes = %(mes)s)                                                  AS fi_subs,
  (SELECT COALESCE(json_agg(v ORDER BY v.dia NULLS LAST, v.concepto), '[]'::json) FROM
     (SELECT concepto, vence_dia AS dia, monto FROM pres_fijos
        WHERE anio = %(anio)s AND mes = %(mes)s AND NOT pagado
      UNION ALL
      SELECT servicio, cobra_dia, monto FROM pres_suscripciones
        WHERE anio = %(anio)s AND mes = %(mes)s AND NOT pagado) v)                            AS fi_sin_pagar,
  (SELECT COUNT(*) FROM pres_fijos WHERE anio = %(anio)s AND mes = %(mes)s AND cuota_id IS NULL)
   + (SELECT COUNT(*) FROM pres_suscripciones WHERE anio = %(anio)s AND mes = %(mes)s)       AS fi_recurrentes,
  (SELECT COUNT(*) FROM pres_fijos WHERE anio = %(anio_ant)s AND mes = %(mes_ant)s AND cuota_id IS NULL)
   + (SELECT COUNT(*) FROM pres_suscripciones
        WHERE anio = %(anio_ant)s AND mes = %(mes_ant)s)                                       AS fi_recurrentes_ant,
  (SELECT json_object_agg(categoria, total) FROM
     (SELECT categoria, SUM(monto) AS total FROM pres_gastos
      WHERE fecha BETWEEN %(inicio_mes)s AND %(fin_mes)s GROUP BY categoria) g)               AS fi_gastado,
  (SELECT COALESCE(json_agg(c), '[]'::json) FROM ({cumples}) c)                                AS aw_cumples,
  (SELECT COALESCE(json_agg(x ORDER BY x.gastado / x.limite DESC), '[]'::json) FROM
     (SELECT r.nombre, r.limite, COALESCE(SUM(g.monto), 0) AS gastado
      FROM pres_rubros r LEFT JOIN pres_gastos g
        ON g.rubro = r.nombre AND g.fecha BETWEEN %(inicio_mes)s AND %(fin_mes)s
      WHERE r.limite > 0 GROUP BY r.nombre, r.limite) x
     WHERE x.gastado >= x.limite * %(limite_aviso)s)                                          AS fi_rubros
""".replace("{recompra_lineas}", recompra.SQL_LINEAS).replace("{cumples}", cumpleanos.SQL_TODOS).replace("{recompra_contactados}", recompra.SQL_CONTACTADOS)


ESPERA = 6          # segundos máximos esperando la base antes de dejar el inicio sin avisos
REINTENTAR = 60     # tras una falla, segundos sin volver a intentar

def _consultar(hoy):
    inicio = hoy.replace(day=1)
    fin = (inicio + timedelta(days=32)).replace(day=1) - timedelta(days=1)
    inicio_ant = (inicio - timedelta(days=1)).replace(day=1)
    recompra.crear_tablas()       # la consulta usa sus columnas: tienen que existir (se hace una sola vez)
    from amway import datos as adb
    adb.crear_tabla_metas()
    from finanzas import datos as pdb
    pdb.crear_tablas()            # rubros y límites
    cumpleanos.preparar()
    con = conectar(espera=ESPERA)
    try:
        # Consulta directa (con %(nombre)s): el marcador "?" del envoltorio no sirve para parámetros con nombre
        cur = con._c.execute(_SQL, {"desde_agotados": (hoy - timedelta(days=DIAS_AGOTADOS)).isoformat(),
                                    "inicio_mes": inicio.isoformat(), "fin_mes": fin.isoformat(),
                                    "anio": hoy.year, "mes": hoy.month,
                                    "hoy": hoy.isoformat(), "dias_garantia": DIAS_GARANTIA,
                                    "limite_aviso": LIMITE_AVISO,
                                    "hace_demora": (hoy - timedelta(days=DIAS_DEMORA_TALLER)).isoformat(),
                                    "anio_ant": inicio_ant.year, "mes_ant": inicio_ant.month,
                                    **recompra.parametros(hoy)})
        return dict(cur.fetchone())
    finally:
        con.close()


# ------------------------------------------------------------------ armado de los avisos
def _aviso(texto, destino, tono="normal", detalle=None):
    """tono: 'alerta' (hay que hacer algo), 'normal' (para tener en cuenta) u 'ok' (todo bien)."""
    return {"texto": texto, "detalle": detalle, "destino": destino, "tono": tono}


def _plural(n, uno, varios):
    return f"{n} {uno if n == 1 else varios}"


def _avisos_amway(d, hoy):
    avisos = []
    ir = {"sistema": "amway", "amway_seccion": "🧾 Pedidos"}
    if d["aw_meta_puntos"]:
        from amway import datos as adb
        meta, puntos = float(d["aw_meta_puntos"]), float(d["aw_puntos_mes"])
        ratio, faltan, dias, por_dia, va_bien = adb.ritmo_meta(puntos, meta, hoy, hoy.year, hoy.month)
        destino = {"sistema": "amway", "amway_seccion": "📅 Ventas del mes"}
        if faltan <= 0:
            avisos.append(_aviso(f"¡Meta de puntos cumplida! {numero(puntos)} de {numero(meta)}", destino, "ok"))
        else:
            avisos.append(_aviso(f"Puntos del mes: {numero(puntos)} de {numero(meta)} ({ratio:.0%})", destino,
                                 "ok" if va_bien else "alerta",
                                 f"Te faltan {numero(faltan)} · {'vas bien' if va_bien else 'vas atrasado'}"))
    ofrecer = recompra.calcular(d["aw_recompra_lineas"] or [], d["aw_recontactos"] or [], hoy)
    if ofrecer:
        nombres = ", ".join(p["nombre"] for p in ofrecer[:2]) + (
            f" y {len(ofrecer) - 2} más" if len(ofrecer) > 2 else "")
        avisos.append(_aviso(f"{_plural(len(ofrecer), 'persona', 'personas')} para volver a ofrecer",
                             {"sistema": "amway", "amway_seccion": "👥 Clientes",
                              "cli_pestana": "🔁 Para volver a ofrecer"}, detalle=nombres))
    for p in cumpleanos.filtrar(d.get("aw_cumples") or [], hoy):
        texto = (f"🎂 Hoy es el cumpleaños de {p['nombre']}" if p["en_dias"] == 0 else
                 f"🎈 {p['nombre']} cumple años {cumpleanos.cuando(p['en_dias'])}")
        avisos.append(_aviso(texto, {"sistema": "amway", "amway_seccion": "👥 Clientes", "cli_pestana": "🎂 Cumpleaños"},
                             "alerta" if p["en_dias"] == 0 else "normal", "Mandale un saludo por WhatsApp"))
    if d["aw_deuda"] > 0.5:
        avisos.append(_aviso(f"{_plural(d['aw_deudores'], 'persona te debe', 'personas te deben')} "
                             f"{pesos(d['aw_deuda'])}", {**ir, "ped_pestana": "💸 Quién me debe"}, "alerta"))
    if d["aw_listos"]:
        avisos.append(_aviso(f"{_plural(d['aw_listos'], 'pedido listo', 'pedidos listos')} para entregar",
                             {**ir, "ped_pestana": "📋 Pedidos", "ped_filtro": "Por entregar"}, "alerta"))
    if d["aw_comprar_unid"]:
        avisos.append(_aviso(f"Falta comprar {_plural(d['aw_comprar_unid'], 'unidad', 'unidades')} "
                             f"({_plural(d['aw_comprar_prod'], 'producto', 'productos')}) para pedidos",
                             {"sistema": "amway", "amway_seccion": "📦 Stock",
                              "stock_pestana": "📝 Lista para comprar"}))
    agotados = d["aw_agotados"] or []
    if agotados:
        nombres = ", ".join(agotados[:2]) + (f" y {len(agotados) - 2} más" if len(agotados) > 2 else "")
        avisos.append(_aviso(f"Sin stock: {nombres}", {"sistema": "amway", "amway_seccion": "📦 Stock",
                                                       "stock_pestana": "📦 Mi stock"},
                             detalle="Los vendiste en los últimos 2 meses"))
    return avisos


def _avisos_astech(d):
    avisos = []
    taller = {"sistema": "astech", "astech_seccion": "🔧 Taller", "taller_pestana": "🛠️ En el taller"}
    if d["at_listos"]:
        viejos = d["at_listos_viejos"]
        avisos.append(_aviso(f"{_plural(d['at_listos'], 'equipo listo', 'equipos listos')} para retirar",
                             {**taller, "taller_filtro": "listo"}, "alerta",
                             f"{_plural(viejos, 'lleva', 'llevan')} más de {DIAS_DEMORA_TALLER} días sin retirar"
                             if viejos else "Avisale al cliente por WhatsApp"))
    if d["at_demorados"]:
        avisos.append(_aviso(f"{_plural(d['at_demorados'], 'equipo', 'equipos')} hace más de "
                             f"{DIAS_DEMORA_TALLER} días sin avanzar en el taller",
                             {**taller, "taller_filtro": "Todos"}, "alerta"))
    otros = d["at_en_taller"] - d["at_listos"] - d["at_demorados"]
    if otros > 0:
        avisos.append(_aviso(f"{_plural(otros, 'equipo', 'equipos')} en reparación",
                             {**taller, "taller_filtro": "Todos"}))
    if d.get("at_garantias"):
        avisos.append(_aviso(f"{_plural(d['at_garantias'], 'garantía vence', 'garantías vencen')} en los "
                             f"próximos {DIAS_GARANTIA} días",
                             {"sistema": "astech", "astech_seccion": "🔧 Taller",
                              "taller_pestana": "🤝 Entregados y garantías", "garantia_por_vencer": True},
                             detalle="Buen momento para preguntarle al cliente si anda todo bien"))
    if d["at_deuda_ars"] > 0.5 or d["at_deuda_usd"] > 0.005:
        montos = " + ".join(([pesos(d["at_deuda_ars"])] if d["at_deuda_ars"] > 0.5 else [])
                            + ([dolares(d["at_deuda_usd"])] if d["at_deuda_usd"] > 0.005 else []))
        avisos.append(_aviso(f"{_plural(d['at_deudores'], 'cliente te debe', 'clientes te deben')} {montos}",
                             {"sistema": "astech", "astech_seccion": "📊 Estadísticas"}, "alerta"))
    bajos = d["at_bajo_stock"] or []
    if bajos:
        nombres = ", ".join(bajos[:2]) + (f" y {len(bajos) - 2} más" if len(bajos) > 2 else "")
        avisos.append(_aviso(f"Por agotarse: {nombres}", {"sistema": "astech", "astech_seccion": "📦 Productos",
                                                           "prod_bajo_stock": True}))
    if d["at_cobros_hoy"]:
        avisos.append(_aviso(f"Hoy cobraste {pesos(d['at_caja_hoy_ars'])}",
                             {"sistema": "astech", "astech_seccion": "💰 Caja"}, "ok",
                             _plural(d["at_cobros_hoy"], "cobro", "cobros")))
    v, r = d["at_ventas_mes"], d["at_reparaciones_mes"]
    hechos = ([_plural(v, "venta", "ventas")] if v else []) + ([_plural(r, "reparación", "reparaciones")] if r else [])
    if hechos:
        avisos.append(_aviso(f"Este mes: {' y '.join(hechos)}",
                             {"sistema": "astech", "astech_seccion": "📊 Estadísticas"}))
    return avisos


def _avisos_vencimientos(d, hoy, ir):
    """Gastos fijos y suscripciones del mes sin pagar: los vencidos y los que vencen en los próximos días."""
    ir_mes = {**ir, "fin_pestana": "🗓️ Mes"}
    avisos = []
    if not d["fi_recurrentes"] and d["fi_recurrentes_ant"]:
        avisos.append(_aviso("Todavía no copiaste los fijos y suscripciones del mes pasado", ir_mes, "alerta",
                             "Tocá «Copiar fijos y suscripciones del mes anterior»"))
    vencidos, proximos = [], []
    for v in d["fi_sin_pagar"] or []:
        if v["dia"] is None:
            continue
        faltan = int(v["dia"]) - hoy.day
        if faltan < 0:
            vencidos.append(v)
        elif faltan <= DIAS_AVISO_VENCE:
            proximos.append((faltan, v))
    if vencidos:
        nombres = ", ".join(v["concepto"] for v in vencidos[:2]) + (
            f" y {len(vencidos) - 2} más" if len(vencidos) > 2 else "")
        total = sum(float(v["monto"] or 0) for v in vencidos)
        avisos.append(_aviso(f"Vencido sin marcar pagado: {nombres}", ir_mes, "alerta",
                             f"{pesos(total)} · si ya lo pagaste, marcalo como pagado"))
    for faltan, v in proximos[:3]:
        cuando = "hoy" if faltan == 0 else "mañana" if faltan == 1 else f"en {faltan} días"
        avisos.append(_aviso(f"{v['concepto']} vence {cuando}", ir_mes, "alerta" if faltan <= 1 else "normal",
                             f"{pesos(float(v['monto'] or 0))} · todavía sin pagar"))
    if len(proximos) > 3:
        avisos.append(_aviso(f"Y {len(proximos) - 3} vencimientos más esta semana", ir_mes))
    return avisos


def _avisos_finanzas(d, hoy):
    ir = {"sistema": "finanzas", "pm_anio": hoy.year, "pm_mes": hoy.month}
    return _avisos_vencimientos(d, hoy, ir) + _avisos_presupuesto(d, hoy, ir) + _avisos_rubros(d, ir)


def _avisos_rubros(d, ir):
    avisos = []
    for r in d.get("fi_rubros") or []:
        if r["gastado"] > r["limite"]:
            avisos.append(_aviso(f"Te pasaste {pesos(r['gastado'] - r['limite'])} del límite de {r['nombre']}",
                                 {**ir, "fin_pestana": "💸 Día a día"}, "alerta",
                                 f"Llevás {pesos(r['gastado'])} de {pesos(r['limite'])}"))
        else:
            avisos.append(_aviso(f"{r['nombre']}: ya usaste el {r['gastado'] / r['limite']:.0%} del límite",
                                 {**ir, "fin_pestana": "💸 Día a día"}, "normal",
                                 f"Te quedan {pesos(r['limite'] - r['gastado'])} este mes"))
    return avisos


def _avisos_presupuesto(d, hoy, ir):
    from finanzas import datos as pdb      # acá adentro: así el inicio no depende de cargar Finanzas antes
    mes = MESES[hoy.month - 1]
    if d["fi_ingresos"] <= 0:
        return [_aviso(f"Todavía no cargaste los ingresos de {mes}", {**ir, "fin_pestana": "🗓️ Mes"}, "alerta")]
    cfg = d["fi_config"] or {"anio": hoy.year, "mes": hoy.month, **pdb.CONFIG_POR_DEFECTO}
    gastado = {c: float((d["fi_gastado"] or {}).get(c, 0) or 0) for c in pdb.CATEGORIAS}
    r = pdb._calcular(cfg, float(d["fi_ingresos"]), float(d["fi_fijos"]), float(d["fi_subs"]), gastado)
    ir_dia = {**ir, "fin_pestana": "💸 Día a día"}
    if r["libre"] <= 0:
        return [_aviso(f"En {mes} no te queda libre para gastar", {**ir, "fin_pestana": "🗓️ Mes"}, "alerta",
                       "El ahorro, los fijos y las suscripciones se llevan todo")]
    usado = r["total_gastado"] / r["libre"]
    resta = r["libre"] - r["total_gastado"]
    # Cuánto "debería" llevar gastado a esta altura del mes, si gastara parejo
    ultimo_dia = ((hoy.replace(day=1) + timedelta(days=32)).replace(day=1) - timedelta(days=1)).day
    esperado = hoy.day / ultimo_dia
    if resta < 0:
        return [_aviso(f"Te pasaste {pesos(-resta)} del libre de {mes}", ir_dia, "alerta")]
    tono = "alerta" if usado > esperado + 0.1 else "ok"
    ritmo = "vas más rápido que el mes" if tono == "alerta" else "vas bien para el día del mes"
    return [_aviso(f"Gastaste {usado:.0%} del libre de {mes}", ir_dia, tono,
                   f"Te quedan {pesos(resta)} · {ritmo}")]


@st.cache_data(ttl=600, show_spinner=False)
def calcular(hoy):
    """{sistema: [avisos]}. Si algo falla (por ejemplo, una tabla que todavía no existe), ese sistema queda sin
    avisos: el inicio nunca debe dejar de mostrarse por esto."""
    try:
        d = _consultar(hoy)
    except SinConexion:
        raise          # no se guarda en memoria: se reintenta más tarde
    except Exception:
        return {}
    resultado = {}
    for clave, armar in (("astech", _avisos_astech), ("finanzas", lambda d: _avisos_finanzas(d, hoy)),
                         ("amway", lambda d: _avisos_amway(d, hoy))):
        try:
            resultado[clave] = armar(d)
        except Exception:
            resultado[clave] = []
    return resultado


def refrescar():
    """Se llama al volver al inicio: lo que hiciste en un sistema puede cambiar los avisos."""
    calcular.clear()


def ir(destino):
    """Callback de un aviso: abre el sistema en la pantalla (y pestaña) justa."""
    for clave, valor in destino.items():
        st.session_state[clave] = valor


# ------------------------------------------------------------------ dibujo
def mostrar(sistemas_ui):
    """Una tarjeta por sistema, debajo de los íconos, en el mismo orden.
    Si la base no responde, no traba el inicio: muestra el motivo en chiquito y no reintenta por un minuto."""
    falla = st.session_state.get("avisos_falla")
    if falla and time.monotonic() - falla[0] < REINTENTAR:
        st.caption(f"⚠️ No se pudieron cargar los avisos: {falla[1]}")
        return
    try:
        avisos = calcular(date.today())
    except SinConexion as e:
        st.session_state["avisos_falla"] = (time.monotonic(), str(e))
        st.caption(f"⚠️ No se pudieron cargar los avisos: {e}")
        return
    st.session_state.pop("avisos_falla", None)
    if not avisos:
        return
    with st.container(key="inicio_avisos"):
        columnas = st.columns(len(sistemas_ui), gap="medium")
        for col, (clave, s) in zip(columnas, sistemas_ui.items()):
            lista = avisos.get(clave, [])
            with col, st.container(key=f"avisos_{clave}"):
                st.markdown(f"<div class='aviso-titulo' style='--c:{s['c1']}'>{s['nombre']}</div>",
                            unsafe_allow_html=True)
                if not lista:
                    st.markdown("<div class='aviso-vacio'>✓ Todo al día</div>", unsafe_allow_html=True)
                for n, a in enumerate(lista):
                    etiqueta = a["texto"] + (f"\n\n{a['detalle']}" if a["detalle"] else "")
                    st.button(etiqueta.replace("$", "\\$"), key=f"aviso_{a['tono']}_{clave}_{n}", on_click=ir,
                              args=(a["destino"],), width="stretch")
