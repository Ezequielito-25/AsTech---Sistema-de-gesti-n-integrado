"""Importar los movimientos del banco o de Mercado Pago (archivo CSV o Excel) como gastos del día a día.

- Reconoce solo las columnas (fecha, concepto, importe o débito/crédito) aunque el archivo traiga renglones
  de encabezado del banco antes de la tabla; si se equivoca, se eligen a mano.
- Entiende importes argentinos ("$ -1.234,56") y en formato inglés ("-1234.56").
- Toma solo los gastos (salidas de plata) y propone el rubro según el concepto: primero lo que aprendió de
  importaciones anteriores, después palabras conocidas (Carrefour → Supermercado, YPF → Combustible…).
- Marca y no vuelve a cargar lo que ya estaba (misma fecha, concepto e importe).
"""
import csv
import io
import re
from datetime import date, datetime

import pandas as pd
import streamlit as st

from comun.db import normalizar
from comun.formato import md, pesos
from finanzas import datos as pdb

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
         "noviembre", "diciembre"]

_FECHA = ("fecha", "date", "dia")
_CONCEPTO = ("descripcion", "concepto", "detalle", "movimiento", "description", "transaction_type", "comercio",
             "establecimiento", "referencia")
_DEBITO = ("debito", "egreso", "cargo", "debe")
_CREDITO = ("credito", "ingreso", "abono", "haber")
_IMPORTE = ("importe", "monto", "amount", "valor", "net_amount", "pesos", "total")
_NO_IMPORTE = ("saldo", "balance", "dolar", "usd", "u$s")

# Palabras conocidas → rubro (solo se usa si ese rubro existe en tu lista)
PALABRAS = {
    "Supermercado": ["carrefour", "coto", "jumbo", "disco", "vea", "dia", "supermercado", "changomas",
                     "la anonima", "cooperativa obrera", "toledo", "chango mas", "makro", "vital", "maxiconsumo",
                     "almacen", "verduleria", "carniceria", "dietetica", "autoservicio"],
    "Combustible y transporte": ["ypf", "shell", "axion", "puma energy", "gulf", "sube", "uber", "cabify", "didi",
                                 "estacionamiento", "peaje", "autopista", "remis", "taxi", "nafta"],
    "Farmacia y salud": ["farmacia", "farmacity", "drogueria", "osde", "swiss medical", "galeno", "medico",
                         "odontolog", "laboratorio", "optica"],
    "Comida afuera y delivery": ["rappi", "pedidosya", "pedidos ya", "mcdonald", "burger king", "starbucks",
                                 "mostaza", "restaurant", "resto", "parrilla", "pizzeria", "heladeria", "cafe",
                                 "bar", "rotiseria", "grido", "freddo", "havanna"],
    "Salidas y ocio": ["cine", "cinemark", "hoyts", "teatro", "ticketek", "entradas", "boliche", "steam",
                       "playstation", "xbox", "spotify", "netflix", "disney", "hbo", "max.com", "prime video"],
    "Ropa": ["zara", "dexter", "nike", "adidas", "falabella", "indumentaria", "zapateria", "calzado", "grimoldi",
             "kevingston", "levi", "topper", "solo deportes"],
    "Hogar": ["easy", "sodimac", "ferreteria", "pintureria", "mueble", "bazar", "blaisten", "electro", "fravega",
              "garbarino", "musimundo", "cetrogar", "naldo"],
    "Regalos": ["regaleria", "jugueteria", "floreria", "libreria"],
}


# ------------------------------------------------------------------ leer el archivo
def _filas_csv(datos):
    for codificacion in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            texto = datos.decode(codificacion)
            break
        except UnicodeDecodeError:
            continue
    muestra = "\n".join(texto.splitlines()[:40])
    separadores = {s: muestra.count(s) for s in (";", ",", "\t", "|")}
    sep = max(separadores, key=separadores.get)
    return [fila for fila in csv.reader(io.StringIO(texto), delimiter=sep)]


def _es_titulo(fila):
    textos = [normalizar(c).strip() for c in fila if str(c).strip()]
    tiene = lambda palabras: any(any(p in t for p in palabras) for t in textos)   # noqa: E731
    return len(textos) >= 2 and tiene(_FECHA) and (tiene(_IMPORTE) or tiene(_DEBITO))


def leer_tabla(nombre, datos):
    """Tabla de movimientos (DataFrame de textos) del archivo, salteando lo que el banco pone antes del título."""
    if nombre.lower().endswith((".xlsx", ".xls")):
        crudo = pd.read_excel(io.BytesIO(datos), header=None, dtype=object)
        filas = [["" if pd.isna(v) else v for v in fila] for fila in crudo.itertuples(index=False)]
    else:
        filas = _filas_csv(datos)
    filas = [f for f in filas if any(str(c).strip() for c in f)]
    if not filas:
        raise ValueError("El archivo está vacío.")
    inicio = next((i for i, f in enumerate(filas[:40]) if _es_titulo(f)), 0)
    ancho = max(len(f) for f in filas[inicio:])
    titulos, vistos = [], {}
    for i, t in enumerate(list(filas[inicio]) + [""] * (ancho - len(filas[inicio]))):
        t = str(t).strip() or f"Columna {i + 1}"
        vistos[t] = vistos.get(t, 0) + 1
        titulos.append(t if vistos[t] == 1 else f"{t} ({vistos[t]})")
    cuerpo = [list(f) + [""] * (ancho - len(f)) for f in filas[inicio + 1:]]
    return pd.DataFrame(cuerpo, columns=titulos)


def _buscar(columnas, palabras, evitar=()):
    for c in columnas:
        n = normalizar(c)
        if any(p in n for p in palabras) and not any(e in n for e in evitar):
            return c
    return None


def detectar_columnas(df):
    """{"fecha", "concepto", "importe", "debito", "credito"}: nombre de columna o None."""
    cols = list(df.columns)
    debito = _buscar(cols, _DEBITO, _NO_IMPORTE)
    credito = _buscar(cols, _CREDITO, _NO_IMPORTE)
    importe = None if debito else _buscar(cols, _IMPORTE, _NO_IMPORTE + _DEBITO + _CREDITO)
    return {"fecha": _buscar(cols, _FECHA, ("valor",)) or _buscar(cols, _FECHA), "concepto": _buscar(cols, _CONCEPTO),
            "importe": importe, "debito": debito, "credito": credito}


def a_numero(valor):
    """'$ -1.234,56' → -1234.56 · '1,234.56' → 1234.56 · '(500)' → -500 · '' → None."""
    if valor is None or (isinstance(valor, float) and pd.isna(valor)):
        return None
    if isinstance(valor, (int, float)):
        return float(valor)
    texto = str(valor).strip()
    negativo = texto.startswith("(") and texto.endswith(")") or "-" in texto
    texto = re.sub(r"[^\d.,]", "", texto)
    if not texto or not re.search(r"\d", texto):
        return None
    if "," in texto and "." in texto:
        decimal = "," if texto.rfind(",") > texto.rfind(".") else "."
        miles = "." if decimal == "," else ","
        texto = texto.replace(miles, "").replace(decimal, ".")
    elif "," in texto:
        partes = texto.split(",")
        texto = texto.replace(",", ".") if len(partes) == 2 and len(partes[1]) != 3 else texto.replace(",", "")
    elif texto.count(".") > 1 or (texto.count(".") == 1 and len(texto.split(".")[1]) == 3):
        texto = texto.replace(".", "")
    try:
        numero = float(texto)
    except ValueError:
        return None
    return -numero if negativo else numero


def a_fecha(valor):
    if valor is None or valor == "" or (isinstance(valor, float) and pd.isna(valor)):
        return None
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    texto = str(valor).strip()
    if re.match(r"\d{4}-\d{2}-\d{2}", texto):
        try:
            return date.fromisoformat(texto[:10])
        except ValueError:
            return None
    for formato in ("%d/%m/%Y", "%d/%m/%y", "%d-%m-%Y", "%d-%m-%y", "%d.%m.%Y"):
        try:
            return datetime.strptime(texto.split(" ")[0], formato).date()
        except ValueError:
            continue
    return None


def gastos_en_positivo(df, cols):
    """True si en el archivo los gastos vienen en positivo (resumen de tarjeta), False si vienen con signo menos."""
    if cols.get("debito") or not cols.get("importe"):
        return True
    numeros = [n for n in (a_numero(v) for v in df[cols["importe"]]) if n]
    return sum(n > 0 for n in numeros) > len(numeros) / 2 if numeros else False


def movimientos(df, cols, en_positivo):
    """Los gastos del archivo: [{fecha, concepto, monto}] (monto siempre positivo). Saltea ingresos y renglones
    sin fecha o sin importe."""
    resultado = []
    for _, fila in df.iterrows():
        fecha = a_fecha(fila[cols["fecha"]]) if cols.get("fecha") else None
        if not fecha:
            continue
        if cols.get("debito"):
            monto = abs(a_numero(fila[cols["debito"]]) or 0)
        else:
            n = a_numero(fila[cols["importe"]]) if cols.get("importe") else None
            monto = (n if en_positivo else -n) if n else 0
        if monto <= 0.004:
            continue
        concepto = str(fila[cols["concepto"]]).strip() if cols.get("concepto") else ""
        resultado.append({"fecha": fecha, "concepto": concepto or "(sin concepto)", "monto": round(monto, 2)})
    return resultado


# ------------------------------------------------------------------ rubros sugeridos
def clave_regla(concepto):
    """El concepto sin números ni signos: 'COMPRA CARREFOUR 1234 - 05/12' → 'compra carrefour'."""
    return re.sub(r"\s+", " ", re.sub(r"[^a-z ]", " ", normalizar(concepto))).strip()


def sugerir(concepto, reglas, rubros):
    """(rubro, categoria) para un concepto. reglas: {clave: (rubro, categoria)}; rubros: {nombre: categoria}."""
    clave = clave_regla(concepto)
    if clave in reglas:
        rubro, categoria = reglas[clave]
        return (rubro if rubro in rubros else None), categoria
    texto = normalizar(concepto)
    for rubro, palabras in PALABRAS.items():
        # Palabras cortas, enteras ("dia" no es "diario"); las largas, también como comienzo ("odontolog…")
        if rubro in rubros and any(re.search(rf"\b{re.escape(p)}" + (r"\b" if len(p) <= 4 else ""), texto)
                                   for p in palabras):
            return rubro, rubros[rubro]
    return None, "Necesidad"


def preparar(movs, reglas, rubros, existentes):
    """DataFrame para revisar antes de importar."""
    filas = []
    for m in movs:
        rubro, categoria = sugerir(m["concepto"], reglas, rubros)
        repetido = (m["fecha"].isoformat(), normalizar(m["concepto"]).strip(), round(m["monto"], 2)) in existentes
        filas.append({"importar": not repetido, "fecha": m["fecha"], "concepto": m["concepto"], "rubro": rubro,
                      "categoria": categoria, "monto": m["monto"], "nota": "Ya estaba cargado" if repetido else ""})
    return pd.DataFrame(filas, columns=["importar", "fecha", "concepto", "rubro", "categoria", "monto", "nota"])


def importar(df):
    """Carga las filas marcadas y aprende los rubros elegidos. Devuelve (cuántos, meses que tocó)."""
    elegidos = df[df["importar"].fillna(False).astype(bool)]
    gastos, reglas = [], {}
    for _, f in elegidos.iterrows():
        rubro = f["rubro"] if isinstance(f["rubro"], str) and f["rubro"] else None
        categoria = f["categoria"] if f["categoria"] in pdb.CATEGORIAS else "Necesidad"
        gastos.append({"fecha": pd.to_datetime(f["fecha"]).date(), "concepto": f["concepto"], "rubro": rubro,
                       "categoria": categoria, "monto": float(f["monto"])})
        if clave_regla(f["concepto"]):
            reglas[clave_regla(f["concepto"])] = (rubro, categoria)
    n = pdb.agregar_gastos(gastos)
    pdb.guardar_reglas(reglas)
    return n, sorted({(g["fecha"].year, g["fecha"].month) for g in gastos})


# ------------------------------------------------------------------ pantalla
def render():
    with st.expander("📥 Importar movimientos del banco o de Mercado Pago"):
        aviso = st.session_state.pop("fin_imp_aviso", None)
        if aviso:
            st.success(md(aviso))
        st.caption("Descargá los movimientos desde el home banking o desde Mercado Pago (Actividad → Descargar "
                   "reporte) en CSV o Excel y subilo acá. Se cargan solo los gastos, cada uno en el mes de su "
                   "fecha. Antes de importar podés revisar y corregir el rubro: la próxima vez se acuerda.")
        v = st.session_state.setdefault("fin_imp_v", 0)
        archivo = st.file_uploader("Archivo de movimientos", type=["csv", "txt", "xlsx", "xls"], key=f"fin_imp_{v}")
        if archivo is None:
            return
        try:
            df = leer_tabla(archivo.name, archivo.getvalue())
        except Exception as e:     # archivos de bancos: cualquier cosa puede venir mal
            st.error(f"No pude leer el archivo: {e}")
            return

        detectadas = detectar_columnas(df)
        opciones = ["(ninguna)"] + list(df.columns)
        def elegir(col, etiqueta, clave, ayuda=None):
            valor = detectadas.get(clave)
            return col.selectbox(etiqueta, opciones, index=opciones.index(valor) if valor in opciones else 0,
                                 key=f"fin_imp_col_{clave}_{v}", help=ayuda)
        c1, c2, c3, c4 = st.columns(4)
        cols = {"fecha": elegir(c1, "Fecha", "fecha"), "concepto": elegir(c2, "Concepto", "concepto"),
                "importe": elegir(c3, "Importe", "importe", "Una sola columna con el importe (con o sin signo)"),
                "debito": elegir(c4, "o Débito", "debito", "Si el banco separa débitos y créditos, la de débitos")}
        cols = {k: (None if c == "(ninguna)" else c) for k, c in cols.items()}
        if not cols["fecha"] or not (cols["importe"] or cols["debito"]):
            st.warning("Elegí al menos la columna de la fecha y la del importe (o la de débito).")
            st.dataframe(df.head(8), hide_index=True)
            return
        en_positivo = True
        if not cols["debito"]:
            detectado = gastos_en_positivo(df, cols)
            en_positivo = st.radio("En este archivo, los gastos vienen…",
                                   [False, True], index=int(detectado), horizontal=True, key=f"fin_imp_signo_{v}",
                                   format_func=lambda x: "en positivo (resumen de tarjeta)" if x else
                                   "con signo menos (cuenta o Mercado Pago)")
        movs = movimientos(df, cols, en_positivo)
        if not movs:
            st.warning("No encontré gastos con esas columnas. Revisá cuál es la fecha y cuál el importe.")
            st.dataframe(df.head(8), hide_index=True)
            return
        rubros = {r["nombre"]: r["categoria"] for r in pdb.listar_rubros()}
        reglas = {r["clave"]: (r["rubro"], r["categoria"]) for r in pdb.listar_reglas()}
        desde, hasta = min(m["fecha"] for m in movs), max(m["fecha"] for m in movs)
        tabla = preparar(movs, reglas, rubros, pdb.gastos_existentes(desde, hasta))
        repetidos = int((~tabla["importar"]).sum())
        st.caption(md(f"**{len(tabla)} gastos** del {desde:%d/%m/%Y} al {hasta:%d/%m/%Y} por "
                      f"**{pesos(tabla['monto'].sum())}**" + (f" · {repetidos} ya estaban cargados" if repetidos else "")
                      + ". Destildá los que no quieras cargar (por ejemplo, pagos de tarjeta o transferencias)."))
        with st.form(f"form_fin_imp_{v}"):
            editado = st.data_editor(tabla, hide_index=True, width="stretch", key=f"ed_fin_imp_{v}",
                                     disabled=["fecha", "monto", "nota"],
                                     column_config={
                                         "importar": st.column_config.CheckboxColumn("Cargar"),
                                         "fecha": st.column_config.DateColumn("Fecha", format="DD/MM/YYYY"),
                                         "concepto": "Concepto",
                                         "rubro": st.column_config.SelectboxColumn("Rubro", options=list(rubros)),
                                         "categoria": st.column_config.SelectboxColumn(
                                             "Categoría", options=pdb.CATEGORIAS, required=True),
                                         "monto": st.column_config.NumberColumn("Monto ($)", format="localized"),
                                         "nota": ""})
            if st.form_submit_button("📥 Importar los gastos marcados", type="primary"):
                n, meses = importar(editado)
                st.session_state["fin_imp_aviso"] = (
                    f"Se importaron **{n} gastos**"
                    + (f" ({', '.join(f'{MESES[m - 1]} {a}' for a, m in meses)})" if meses else "") + ".")
                st.session_state["fin_imp_v"] = v + 1
                st.rerun()
