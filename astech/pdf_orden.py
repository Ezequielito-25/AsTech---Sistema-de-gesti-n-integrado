"""Comprobante de la orden de reparación en PDF: lo que el cliente dejó en el taller (equipo, accesorios,
falla) y, si ya se entregó, hasta cuándo tiene garantía. Mismo estilo que el presupuesto."""
from datetime import date
from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from astech.datos import ESTADOS, garantia_hasta
from astech.etiqueta import dibujar_qr, texto_qr
from astech.pdf_presupuesto import NOMBRE_EMPRESA, SUBTITULO
from comun.formato import dolares, fecha, pesos

AZUL = colors.HexColor("#1F3A5F")

# Condiciones al pie del comprobante. Cambialas acá si querés otras.
CONDICIONES = [
    "Conserve este comprobante: se pide para retirar el equipo.",
    "El presupuesto puede cambiar si al revisar el equipo aparecen otras fallas; se avisa antes de hacer el trabajo.",
    "La garantía cubre el trabajo realizado, no fallas nuevas ni daños por golpes, líquidos o mal uso.",
    "Le recomendamos hacer una copia de sus datos antes de dejar el equipo.",
]


def _monto(ars, usd):
    partes = [pesos(ars)] if (ars or 0) > 0.005 else []
    if (usd or 0) > 0.005:
        partes.append(dolares(usd))
    return " + ".join(partes) or "A confirmar"


def generar_comprobante(orden):
    """orden: dict de datos.obtener_orden(). Devuelve los bytes del PDF."""
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=1.8 * cm, rightMargin=1.8 * cm,
                            topMargin=1.5 * cm, bottomMargin=1.5 * cm,
                            title=f"Orden de servicio N° {orden['id']} - {orden['cliente']}")
    estilos = getSampleStyleSheet()
    titulo = ParagraphStyle("t", parent=estilos["Title"], textColor=AZUL)
    normal = ParagraphStyle("n", parent=estilos["Normal"], fontSize=10, leading=13)
    pequeno = ParagraphStyle("p", parent=normal, fontSize=8.5, leading=11, textColor=colors.grey)

    def p(texto):
        return Paragraph(escape(str(texto or "—")).replace("\n", "<br/>"), normal)

    historia = [
        Paragraph(f"<b>{NOMBRE_EMPRESA}</b> — {SUBTITULO}", normal),
        Spacer(1, 6),
        Paragraph(f"ORDEN DE SERVICIO N° {orden['id']}", titulo),
        Paragraph(f"<b>Fecha de ingreso:</b> {fecha(orden['fecha'])} &nbsp;&nbsp; "
                  f"<b>Estado:</b> {ESTADOS.get(orden['estado'], ('—',))[0]}", normal),
        Spacer(1, 10),
    ]

    filas = [
        ["Cliente", p(orden["cliente"])],
        ["WhatsApp", p(orden.get("telefono_wp"))],
        ["Equipo", p(orden.get("equipo"))],
        ["N° de serie", p(orden.get("numero_serie"))],
        ["Accesorios que deja", p(orden.get("accesorios") or "Ninguno")],
        ["Falla / trabajo pedido", p(orden.get("descripcion"))],
    ]
    if orden.get("diagnostico"):
        filas.append(["Diagnóstico", p(orden["diagnostico"])])
    filas.append(["Presupuesto", p(_monto(orden["monto_ars"], orden["monto_usd"]))])
    if (orden["pagado_ars"] or 0) > 0.005 or (orden["pagado_usd"] or 0) > 0.005:
        filas.append(["Pagado / seña", p(_monto(orden["pagado_ars"], orden["pagado_usd"]))])
    hasta = garantia_hasta(orden)
    if hasta:
        filas.append(["Entregado", p(fecha(orden["fecha_entrega"]))])
        filas.append(["Garantía", p(f"{orden['garantia_dias']} días, hasta el {fecha(hasta)}")])
    elif orden.get("garantia_dias"):
        filas.append(["Garantía", p(f"{orden['garantia_dias']} días desde la entrega")])

    t = Table(filas, colWidths=[4.6 * cm, 12.4 * cm])
    t.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#BBBBBB")),
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#EAF2FF")),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("TEXTCOLOR", (0, 0), (0, -1), AZUL),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    historia += [t, Spacer(1, 14)]

    historia.append(Paragraph("<b>Condiciones</b>", pequeno))
    for c in CONDICIONES:
        historia.append(Paragraph(f"• {escape(c)}", pequeno))
    historia.append(Spacer(1, 40))

    firmas = Table([["_" * 32, "_" * 32], ["Firma del cliente", f"Recibido por {NOMBRE_EMPRESA}"]],
                   colWidths=[8.5 * cm, 8.5 * cm])
    firmas.setStyle(TableStyle([("ALIGN", (0, 0), (-1, -1), "CENTER"),
                                ("FONTSIZE", (0, 1), (-1, 1), 9),
                                ("TEXTCOLOR", (0, 1), (-1, 1), colors.grey)]))
    historia.append(firmas)
    historia.append(Spacer(1, 8))
    historia.append(Paragraph(f"Impreso el {date.today():%d/%m/%Y}", pequeno))

    lado = 2.4 * cm   # QR de la orden (se escanea desde Taller para abrirla)
    doc.build(historia, onFirstPage=lambda c, d: dibujar_qr(c, texto_qr(orden["id"]), A4[0] - 1.8 * cm - lado,
                                                          A4[1] - 1.2 * cm - lado, lado))
    return buffer.getvalue()
