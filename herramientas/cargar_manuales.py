"""Carga (o vuelve a cargar) el Manual de productos Amway desde los PDF oficiales.

Uso (desde la carpeta del sistema):
    python herramientas/cargar_manuales.py "C:/Users/.../Desktop/Documentos de Amway"

Convierte cada página indicada en amway/manual.py (MARCAS) en una imagen y la guarda en la base,
junto con su texto para el buscador. Reemplaza lo que hubiera antes, todo junto.
Necesita pypdfium2 (viene con pdfplumber) y Pillow (viene con Streamlit).
"""
import io
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pypdfium2 as pdfium  # noqa: E402

from amway import manual  # noqa: E402
from comun import respaldos  # noqa: E402
from comun.db import conectar  # noqa: E402

ANCHO = 900          # píxeles: se lee bien y cada hoja pesa ~70 KB
ANCHO_MINIATURA = 480
CALIDAD = 78


def _webp(img, calidad=CALIDAD):
    salida = io.BytesIO()
    img.save(salida, "WEBP", quality=calidad, method=4)
    return salida.getvalue()


def _miniatura(img):
    """Recorte horizontal de la portada (para la tarjeta de la marca)."""
    alto = round(img.height * ANCHO_MINIATURA / img.width)
    chica = img.resize((ANCHO_MINIATURA, alto))
    alto_recorte = round(ANCHO_MINIATURA * 0.8)
    arriba = round((alto - alto_recorte) * 0.35)
    return _webp(chica.crop((0, arriba, ANCHO_MINIATURA, arriba + alto_recorte)), 80)


def generar(carpeta):
    documentos, filas = {}, []
    for marca in manual.MARCAS:
        for orden_seccion, (seccion, archivo, paginas) in enumerate(marca["secciones"]):
            if archivo not in documentos:
                documentos[archivo] = pdfium.PdfDocument(os.path.join(carpeta, archivo))
            pdf = documentos[archivo]
            for orden, numero in enumerate(paginas):
                pagina = pdf[numero - 1]
                img = pagina.render(scale=ANCHO / pagina.get_width()).to_pil().convert("RGB")
                texto = manual.limpiar_texto(pagina.get_textpage().get_text_range())
                es_portada = marca["portada"] == (archivo, numero) and not any(
                    f[0] == marca["clave"] and f[-1] is not None for f in filas)
                filas.append((marca["clave"], seccion, orden_seccion, orden, archivo, numero, texto,
                              _webp(img), _miniatura(img) if es_portada else None))
            print(f"  {marca['nombre']} · {seccion}: {len(paginas)} páginas")
    return filas


def guardar(filas):
    respaldos.preparar()      # asegura que el respaldo diario no incluya estas imágenes
    manual.crear_tabla()
    con = conectar()
    con.execute("DELETE FROM amway_manual")
    con.executemany(
        "INSERT INTO amway_manual (marca, seccion, orden_seccion, orden, archivo, pagina_pdf, texto, imagen, "
        "miniatura) VALUES (?,?,?,?,?,?,?,?,?)", filas)
    con.commit()
    con.close()


if __name__ == "__main__":
    carpeta = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/Desktop/Documentos de Amway")
    print("Convirtiendo páginas…")
    filas = generar(carpeta)
    total = sum(len(f[7]) for f in filas)
    print(f"{len(filas)} páginas, {total / 1024 / 1024:.1f} MB. Guardando en la base…")
    guardar(filas)
    print("Listo.")
