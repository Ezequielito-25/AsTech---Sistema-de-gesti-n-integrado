"""Escáner de códigos con la cámara (del celular o de la PC): se saca una foto al código y el sistema lo lee.

Lee códigos de barras de productos (EAN-13, UPC, Code 128…) y códigos QR (como el de la etiqueta de cada orden
del taller). Un lector de códigos USB también sirve sin esto: escribe el código en el buscador como un teclado.
"""
import hashlib
import io

import streamlit as st


def leer_codigos(imagen):
    """Textos de los códigos que aparecen en la imagen (bytes de una foto), sin repetir."""
    import zxingcpp
    from PIL import Image, ImageOps
    foto = ImageOps.exif_transpose(Image.open(io.BytesIO(imagen))).convert("RGB")
    vistos = []
    for intento in (foto, ImageOps.grayscale(foto), ImageOps.autocontrast(ImageOps.grayscale(foto))):
        for r in zxingcpp.read_barcodes(intento):
            if r.text and r.text not in vistos:
                vistos.append(r.text)
        if vistos:
            break
    return vistos


def escanear(clave, titulo="📷 Escanear con la cámara", ayuda="Apuntá la cámara al código y sacá la foto."):
    """Muestra un interruptor que abre la cámara. Devuelve el texto leído (una sola vez por foto) o None."""
    if st.session_state.pop(f"{clave}_apagar", False):
        st.session_state[f"{clave}_on"] = False
    if not st.toggle(titulo, key=f"{clave}_on"):
        return None
    foto = st.camera_input(ayuda, key=f"{clave}_cam")
    if foto is None:
        return None
    datos = foto.getvalue()
    huella = hashlib.sha1(datos).hexdigest()
    if st.session_state.get(f"{clave}_ultima") == huella:
        return None            # esta foto ya se leyó
    st.session_state[f"{clave}_ultima"] = huella
    codigos = leer_codigos(datos)
    if not codigos:
        st.warning("No encontré ningún código en la foto. Probá más cerca, con buena luz y el código derecho.")
        return None
    st.session_state[f"{clave}_apagar"] = True     # listo: la cámara se cierra en la próxima vuelta
    return codigos[0]
