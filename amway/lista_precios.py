"""Actualiza el catálogo Amway desde la lista de precios oficial en PDF ("Lista de precios ... Empresarios").

Esa lista trae, para cada producto: nombre, código, precio sugerido al público (= precio cliente),
precio único al empresario, puntos y VNS, agrupados por categoría (Nutrición, Belleza, Cuidado Personal,
Hogar) y por línea (Artistry, Satinique, G&H, etc.).

Los PDF a veces traen errores de tipeo en los números ("$25.876.50" o "$58,840,50" en vez de
"$58.840,50"): el lector los corrige solo.
"""
import io
import re
from datetime import datetime

from comun.db import conectar, digitos, normalizar

CODIGO = re.compile(r"^[A-Z]{0,2}\d{4,6}$")
CATEGORIAS = {"nutrición", "nutricion", "belleza", "cuidado personal", "hogar"}
CAMPOS = ["precio_cliente", "precio_empresario", "puntos", "vns"]


def numero_lista(texto):
    """Número de la lista ('$25.876,50', '16,75'). El último separador seguido de 1-2 cifras es el decimal."""
    t = re.sub(r"[^\d.,]", "", texto or "")
    if not t:
        return None
    pos = max(t.rfind(","), t.rfind("."))
    if pos == -1:
        return float(t)
    decimales = t[pos + 1:]
    entero = re.sub(r"[.,]", "", t[:pos])
    if t[pos] == "," or len(decimales) != 3:
        return float(f"{entero or 0}.{decimales or 0}")
    return float(entero + decimales)          # '9.140' -> 9140 (punto de miles)


def _limpiar_nombre(nombre):
    """Saca las marcas de nota al pie ('Programa NutriHábitos*') y espacios de más."""
    return re.sub(r"\s+", " ", re.sub(r"\*+$", "", nombre or "")).strip()


def _linea(sub):
    return sub.replace("*", "").strip().title() if sub else None


def leer_pdf(contenido):
    """Lee la lista de empresarios (bytes del PDF). Devuelve una lista de productos (dict)."""
    import pdfplumber  # solo hace falta al importar una lista

    productos, categoria, sub = [], None, None
    with pdfplumber.open(io.BytesIO(contenido)) as pdf:
        for pag in pdf.pages:
            for tabla in pag.extract_tables():
                for fila in tabla:
                    celdas = [(c or "").replace("\n", " ").strip() for c in fila]
                    llenas = [c for c in celdas if c]
                    if not llenas:
                        continue
                    idx = next((k for k, c in enumerate(celdas) if CODIGO.match(c)), None)
                    if idx is None:
                        # Fila de título: categoría principal o línea de productos
                        if len(llenas) == 1 and not llenas[0].upper().startswith(("NOMBRE", "PRECIO")):
                            if llenas[0].strip().lower() in CATEGORIAS:
                                if llenas[0] != categoria:
                                    categoria, sub = llenas[0], None
                            else:
                                sub = llenas[0]
                        continue
                    valores = [c for c in celdas[idx + 1:] if c]
                    p = {"codigo": celdas[idx], "nombre": _limpiar_nombre(" ".join(c for c in celdas[:idx] if c)),
                         "categoria": categoria, "subcategoria": _linea(sub)}
                    for k, campo in enumerate(CAMPOS):
                        p[campo] = numero_lista(valores[k]) if k < len(valores) else None
                    if p["nombre"] and p["precio_cliente"]:
                        productos.append(p)
    return productos


def planificar(lista, usar_nombres_oficiales=True):
    """Compara la lista con el catálogo. No cambia nada: devuelve qué se haría.
    {'actualizar': [(producto_actual, datos_nuevos, cambios)], 'nuevos': [...], 'sin_cambios': n,
     'fuera_de_lista': [productos del catálogo que no figuran en la lista]}"""
    con = conectar()
    catalogo = [dict(f) for f in con.execute(
        "SELECT id, nombre, codigo_sitio, categoria, subcategoria, precio_cliente, precio_empresario, puntos, vns "
        "FROM amway_productos").fetchall()]
    con.close()
    por_codigo = {c["codigo_sitio"]: c for c in catalogo if c["codigo_sitio"]}
    por_digitos = {digitos(c["codigo_sitio"]): c for c in catalogo if digitos(c["codigo_sitio"])}
    por_nombre = {normalizar(c["nombre"]): c for c in catalogo}

    plan = {"actualizar": [], "nuevos": [], "sin_cambios": 0, "fuera_de_lista": []}
    usados = set()
    for p in lista:
        actual = (por_codigo.get(p["codigo"]) or por_digitos.get(digitos(p["codigo"]))
                  or por_nombre.get(normalizar(p["nombre"])))
        if not actual or actual["id"] in usados:
            plan["nuevos"].append(p)
            continue
        usados.add(actual["id"])
        # Lo que la lista no trae (por ejemplo, la de clientes no tiene precio empresario) no se toca
        nuevo = {"codigo_sitio": p["codigo"], "categoria": p["categoria"], "subcategoria": p["subcategoria"],
                 **{c: p[c] for c in CAMPOS if p[c] is not None}}
        if usar_nombres_oficiales:
            nuevo["nombre"] = p["nombre"]
        cambios = {k: (actual.get(k), v) for k, v in nuevo.items()
                   if (round(actual.get(k) or 0, 2) != round(v or 0, 2) if k in CAMPOS else (actual.get(k) or None) != v)}
        if cambios:
            plan["actualizar"].append((actual, nuevo, cambios))
        else:
            plan["sin_cambios"] += 1
    plan["fuera_de_lista"] = [c for c in catalogo if c["id"] not in usados]

    # Si se usan los nombres oficiales, evitar choques con nombres que ya existen en otro producto
    if usar_nombres_oficiales:
        ocupados = {normalizar(c["nombre"]): c["id"] for c in catalogo}
        for actual, nuevo, cambios in plan["actualizar"]:
            dueno = ocupados.get(normalizar(nuevo["nombre"]))
            if dueno and dueno != actual["id"]:
                nuevo["nombre"] = actual["nombre"]
                cambios.pop("nombre", None)
    return plan


def aplicar(plan):
    """Guarda el plan: actualiza precios, puntos, categorías (y nombres) y agrega los productos nuevos.
    Todo junto: si algo falla no queda nada a medias. Devuelve (actualizados, agregados)."""
    ahora = datetime.now().isoformat(timespec="seconds")
    con = conectar()
    for actual, nuevo, _ in plan["actualizar"]:
        columnas = list(nuevo)
        con.execute(
            f"UPDATE amway_productos SET {', '.join(c + ' = ?' for c in columnas)}, lista_actualizada = ? WHERE id = ?",
            (*[nuevo[c] for c in columnas], ahora, actual["id"]),
        )
    con.executemany(
        "INSERT INTO amway_productos (nombre, categoria, subcategoria, codigo_sitio, precio_cliente, "
        "precio_empresario, puntos, vns, creado, lista_actualizada) VALUES (?,?,?,?,?,?,?,?,?,?)",
        [(p["nombre"], p["categoria"], p["subcategoria"], p["codigo"], p["precio_cliente"], p["precio_empresario"],
          p["puntos"], p["vns"], ahora, ahora) for p in plan["nuevos"]],
    )
    con.commit()
    con.close()
    return len(plan["actualizar"]), len(plan["nuevos"])
