"""AsTech: etiqueta con QR, escáner (QR de órdenes y códigos de barras de productos) y garantías por vencer."""
import io
from datetime import date

import pdfplumber
import pytest

from astech import datos as db
from astech import etiqueta
from astech.pdf_orden import generar_comprobante
from comun import escaner
from tests.ayuda import correr_pantalla


def _orden(cliente, garantia=30, entregar=False):
    op = db.registrar_operacion("reparacion", cliente, date.today(), "No enciende", 0, 0, 0, 0,
                                equipo={"equipo": "Notebook Lenovo IdeaPad 3 con nombre muy largo", "numero_serie": "S1",
                                        "accesorios": "", "garantia_dias": garantia})
    if entregar:
        db.actualizar_orden(op, "entregado", "Notebook Lenovo", "S1", "", "Fuente", garantia, 0, 0)
    return op


def _foto_del_pdf(pdf):
    """La primera página del PDF como foto (PNG), como si le sacaras una foto con el celular."""
    with pdfplumber.open(io.BytesIO(pdf)) as doc:
        imagen = doc.pages[0].to_image(resolution=300).original
    salida = io.BytesIO()
    imagen.save(salida, format="PNG")
    return salida.getvalue()


def test_la_etiqueta_y_el_comprobante_tienen_un_qr_que_se_lee(cliente_astech):
    op = _orden(cliente_astech)
    o = db.obtener_orden(op)
    pdf = etiqueta.generar_etiqueta(o)
    assert pdf[:4] == b"%PDF"
    assert escaner.leer_codigos(_foto_del_pdf(pdf)) == [f"ASTECH-ORDEN-{op}"]
    assert f"ASTECH-ORDEN-{op}" in escaner.leer_codigos(_foto_del_pdf(generar_comprobante(o)))


@pytest.mark.parametrize("texto, numero", [("ASTECH-ORDEN-15", 15), ("astech-orden-7 ", 7), ("#42", 42),
                                           ("7791234567890", None), ("", None), ("ASTECH-ORDEN-", None)])
def test_numero_de_orden_del_codigo(texto, numero):
    assert etiqueta.orden_del_codigo(texto) == numero


def test_leer_un_codigo_de_barras_de_producto():
    import zxingcpp
    img = zxingcpp.write_barcode_to_image(zxingcpp.create_barcode("7790001234568", zxingcpp.BarcodeFormat.EAN13),
                                          scale=4)
    from PIL import Image
    salida = io.BytesIO()
    Image.fromarray(__import__("numpy").asarray(img)).save(salida, format="PNG")
    assert escaner.leer_codigos(salida.getvalue()) == ["7790001234568"]
    assert escaner.leer_codigos(_foto_del_pdf(etiqueta.generar_etiqueta(
        {"id": 1, "cliente": "X", "fecha": "2026-01-01"}))) == ["ASTECH-ORDEN-1"]


def test_productos_por_codigo_de_barras():
    db.agregar_producto("Mouse Logitech", 20000, 0, None, codigo_barras=" 7790001234561 ")
    db.agregar_producto("Teclado", 30000, 0, None)
    p = db.producto_por_codigo("7790001234561")
    assert p["descripcion"] == "Mouse Logitech" and p["codigo_barras"] == "7790001234561"
    assert db.producto_por_codigo("123") is None and db.producto_por_codigo("") is None
    assert [x["descripcion"] for x in db.buscar_productos("7790001234561")] == ["Mouse Logitech"]
    db.actualizar_producto(p["id"], "Mouse Logitech", 20000, 0, None, None, codigo_barras="")
    assert db.producto_por_codigo("7790001234561") is None


def test_garantias_por_vencer_y_aviso_en_el_inicio(cliente_astech):
    from comun import avisos
    pronto = _orden(cliente_astech, garantia=5, entregar=True)
    _orden(cliente_astech, garantia=60, entregar=True)
    _orden(cliente_astech, garantia=0, entregar=True)
    _orden(cliente_astech, garantia=3)                       # todavía en el taller: no cuenta
    assert [o["id"] for o in db.garantias_por_vencer()] == [pronto]
    textos = [a["texto"] for a in avisos.calcular(date.today())["astech"]]
    assert any("1 garantía vence" in t for t in textos), textos
    from astech.taller import mensajes_orden
    assert "vence el" in mensajes_orden(db.obtener_orden(pronto))[0][1]


def test_escanear_una_etiqueta_abre_la_orden(cliente_astech):
    en_taller = _orden(cliente_astech)
    entregada = _orden(cliente_astech, entregar=True)
    at = correr_pantalla(f"from astech import taller\ntaller.abrir_orden_escaneada('ASTECH-ORDEN-{en_taller}')\n"
                         "taller.render()")
    assert not at.exception
    assert at.session_state["taller_abierta"] == en_taller and at.session_state["taller_buscar"] == f"#{en_taller}"
    at = correr_pantalla(f"from astech import taller\ntaller.abrir_orden_escaneada('ASTECH-ORDEN-{entregada}')\n"
                         "taller.render()")
    assert not at.exception and at.session_state["garantia_buscar"] == f"#{entregada}"
    at = correr_pantalla("from astech import taller\ntaller.abrir_orden_escaneada('9999')\ntaller.render()")
    assert not at.exception and any("no es de una orden" in w.value for w in at.warning)
