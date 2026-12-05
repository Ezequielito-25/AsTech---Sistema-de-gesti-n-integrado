"""Mensajes de WhatsApp listos para mandar: el botón abre el chat con el texto ya escrito y vos solo tocás enviar.

Los números se pasan al formato internacional de Argentina que pide WhatsApp (549 + característica + número),
así funcionan aunque se hayan cargado como "291 400-5566", "0291 15 400-5566" o "+54 9 291 4005566".
"""
from urllib.parse import quote

import streamlit as st

from comun.db import digitos


def numero_wp(telefono):
    """Teléfono como lo cargó el usuario -> número para wa.me (solo dígitos). None si no parece un teléfono."""
    d = digitos(telefono)
    if d.startswith("00"):                 # 0054... (formato internacional con ceros)
        d = d[2:]
    if d.startswith("54"):
        resto = d[2:]
        if resto.startswith("9"):
            resto = resto[1:]
    else:
        resto = d[1:] if d.startswith("0") else d   # 0291... -> 291...
    resto = _sin_15(resto)
    if len(resto) == 10:                   # característica + número: celular argentino
        return "549" + resto
    internacional = str(telefono or "").strip().startswith(("+", "00"))
    if internacional and not d.startswith("54") and 10 <= len(d) <= 15:
        return d                           # número de otro país escrito con + (ej. +34 612 345 678)
    return None


def numero_mal_cargado(telefono):
    """True si hay un teléfono escrito pero no se puede usar para WhatsApp (faltan o sobran números)."""
    return bool(digitos(telefono)) and not numero_wp(telefono)


def _sin_15(numero):
    """'291154005566' -> '2914005566' (el 15 de los celulares no va en WhatsApp)."""
    if len(numero) == 12:
        for largo in (2, 3, 4):            # la característica tiene 2, 3 o 4 dígitos
            if numero[largo:largo + 2] == "15":
                return numero[:largo] + numero[largo + 2:]
    return numero


def link(telefono, texto):
    numero = numero_wp(telefono)
    return f"https://wa.me/{numero}?text={quote(texto)}" if numero else None


def boton(etiqueta, telefono, texto, key=None, contenedor=st, ancho="content"):
    """Botón que abre WhatsApp con el mensaje. Si no hay teléfono cargado, avisa en chiquito."""
    url = link(telefono, texto)
    if url:
        contenedor.link_button(etiqueta, url, key=key, width=ancho)
    else:
        contenedor.caption(aviso_sin_numero(telefono))
    return bool(url)


def aviso_sin_numero(telefono):
    if numero_mal_cargado(telefono):
        return (f"📵 Revisá el WhatsApp cargado ({telefono}): faltan o sobran números. "
                "Tiene que ser característica + número, ej. 291 400-5566.")
    return "📵 Sin WhatsApp cargado"


def primer_nombre(nombre):
    """'Ana María Gómez' -> 'Ana' (el saludo suena más natural)."""
    partes = (nombre or "").strip().split()
    return partes[0].capitalize() if partes else ""


def lista(cosas, maximo=6):
    """['A', 'B', 'C'] -> 'A, B y C' (y 'y N más' si son muchas)."""
    cosas = [c for c in cosas if c]
    if len(cosas) > maximo:
        cosas = cosas[:maximo] + [f"{len(cosas) - maximo} más"]
    if len(cosas) <= 1:
        return "".join(cosas)
    return ", ".join(cosas[:-1]) + " y " + cosas[-1]
