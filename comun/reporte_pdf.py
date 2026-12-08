"""Armado de reportes en PDF con el mismo estilo para los tres sistemas: título, y secciones con tablas
(la primera fila es el encabezado) o párrafos."""
from datetime import datetime
from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

ANCHO_UTIL = 17.4 * cm
COLORES = {"astech": "#1F3A5F", "finanzas": "#5B3F8C", "amway": "#1E6B45"}


def seccion(titulo, filas=None, anchos=None, texto=None, nota=None):
    """filas: [[encabezado...], [fila...], ...]. anchos: proporciones (se reparten en el ancho de la hoja)."""
    return {"titulo": titulo, "filas": filas, "anchos": anchos, "texto": texto, "nota": nota}


def documento(titulo, subtitulo, secciones, sistema="astech", encabezado="Sistema de gestión"):
    color = colors.HexColor(COLORES.get(sistema, "#1F3A5F"))
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=1.8 * cm, rightMargin=1.8 * cm,
                            topMargin=1.5 * cm, bottomMargin=1.5 * cm, title=f"{titulo} - {subtitulo}")
    est = getSampleStyleSheet()
    normal = ParagraphStyle("n", parent=est["Normal"], fontSize=9.5, leading=12.5)
    celda = ParagraphStyle("c", parent=normal, fontSize=9, leading=11.5)
    h2 = ParagraphStyle("h2", parent=est["Heading2"], textColor=color, fontSize=13, spaceBefore=8, spaceAfter=4)
    gris = ParagraphStyle("g", parent=normal, fontSize=8.5, textColor=colors.grey)

    historia = [
        Paragraph(f"<b>{escape(encabezado)}</b>", normal),
        Spacer(1, 4),
        Paragraph(escape(titulo), ParagraphStyle("t", parent=est["Title"], textColor=color, spaceAfter=2)),
        Paragraph(escape(subtitulo), ParagraphStyle("s", parent=normal, alignment=1, textColor=colors.grey)),
        Spacer(1, 10),
    ]
    for s in secciones:
        bloque = [Paragraph(escape(s["titulo"]), h2)]
        if s.get("texto"):
            bloque.append(Paragraph(escape(s["texto"]).replace("\n", "<br/>"), normal))
        if s.get("filas") and len(s["filas"]) > 1:
            n = len(s["filas"][0])
            proporciones = s.get("anchos") or [1] * n
            total = sum(proporciones)
            anchos = [ANCHO_UTIL * p / total for p in proporciones]
            filas = [[Paragraph(f"<b>{escape(str(v))}</b>", ParagraphStyle("e", parent=celda, textColor=colors.white))
                      for v in s["filas"][0]]]
            filas += [[Paragraph(escape("" if v is None else str(v)), celda) for v in fila] for fila in s["filas"][1:]]
            t = Table(filas, colWidths=anchos, repeatRows=1)
            t.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), color),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CCCCCC")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F4F6FA")]),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]))
            bloque.append(t)
        elif s.get("filas") is not None:
            bloque.append(Paragraph("Sin datos en este período.", gris))
        if s.get("nota"):
            bloque += [Spacer(1, 3), Paragraph(escape(s["nota"]), gris)]
        historia += [KeepTogether(bloque), Spacer(1, 6)]
    historia += [Spacer(1, 10), Paragraph(f"Generado el {datetime.now():%d/%m/%Y %H:%M}", gris)]
    doc.build(historia)
    return buffer.getvalue()
