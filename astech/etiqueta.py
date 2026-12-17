"""Etiqueta para pegar en cada equipo que entra al taller: número de orden grande, cliente, equipo, fecha y un QR.

El QR se escanea desde Taller (📷 Escanear etiqueta) y abre esa orden. Tamaño 62 × 40 mm: entra en las
impresoras de etiquetas (rollo de 62 mm) y también se puede imprimir en una hoja común y recortar
(imprimir a «tamaño real», sin ajustar a la página).
"""
import re
from io import BytesIO

from reportlab.graphics import renderPDF
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.lib.utils import simpleSplit
from reportlab.pdfgen import canvas

from astech.pdf_presupuesto import NOMBRE_EMPRESA
from comun.formato import fecha

ANCHO, ALTO = 62 * mm, 40 * mm
AZUL = colors.HexColor("#1F3A5F")
PREFIJO = "ASTECH-ORDEN-"


def texto_qr(orden_id):
    return f"{PREFIJO}{orden_id}"


def orden_del_codigo(texto):
    """N° de orden de un código escaneado (el QR de la etiqueta o «#123»), o None."""
    m = re.fullmatch(rf"\s*(?:{PREFIJO}|#)(\d+)\s*", texto or "", re.IGNORECASE)
    return int(m.group(1)) if m else None


def dibujar_qr(c, texto, x, y, lado):
    qr = QrCodeWidget(texto, barLevel="M")
    x0, y0, x1, y1 = qr.getBounds()
    d = Drawing(lado, lado, transform=[lado / (x1 - x0), 0, 0, lado / (y1 - y0), 0, 0])
    d.add(qr)
    renderPDF.draw(d, c, x, y)


def _recortar(c, texto, fuente, tam, ancho):
    texto = texto or ""
    while texto and c.stringWidth(texto, fuente, tam) > ancho:
        texto = texto[:-2] + "…" if len(texto) > 2 else ""
    return texto


def generar_etiqueta(orden):
    """orden: dict de datos.obtener_orden(). Devuelve los bytes del PDF (una etiqueta)."""
    buffer = BytesIO()
    c = canvas.Canvas(buffer, pagesize=(ANCHO, ALTO))
    c.setTitle(f"Etiqueta orden {orden['id']}")
    margen = 2.5 * mm
    lado_qr = 25 * mm
    dibujar_qr(c, texto_qr(orden["id"]), ANCHO - margen - lado_qr + 1.5 * mm, (ALTO - lado_qr) / 2, lado_qr)

    ancho = ANCHO - lado_qr - 2 * margen
    x, y = margen, ALTO - margen - 2.5 * mm
    c.setFillColor(AZUL)
    c.setFont("Helvetica-Bold", 7)
    c.drawString(x, y, _recortar(c, NOMBRE_EMPRESA, "Helvetica-Bold", 7, ancho))
    numero = f"N° {orden['id']}"
    tam = 18
    while tam > 9 and c.stringWidth(numero, "Helvetica-Bold", tam) > ancho:
        tam -= 1
    y -= 7.5 * mm
    c.setFont("Helvetica-Bold", tam)
    c.drawString(x, y, numero)
    c.setFillColor(colors.black)
    y -= 5 * mm
    c.setFont("Helvetica-Bold", 7.5)
    c.drawString(x, y, _recortar(c, orden["cliente"], "Helvetica-Bold", 7.5, ancho))
    c.setFont("Helvetica", 6.5)
    lineas = simpleSplit(orden.get("equipo") or "", "Helvetica", 6.5, ancho)
    if len(lineas) > 2:
        lineas = [lineas[0], _recortar(c, " ".join(lineas[1:]), "Helvetica", 6.5, ancho)]
    for linea in lineas:
        y -= 3.3 * mm
        c.drawString(x, y, linea)
    c.drawString(x, margen + 0.5 * mm, f"Ingresó: {fecha(orden['fecha'])}")
    c.showPage()
    c.save()
    return buffer.getvalue()
