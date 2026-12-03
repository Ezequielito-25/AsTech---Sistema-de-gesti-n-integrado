"""Formato argentino para mostrar números, plata y fechas: $ 1.500.000,50 · 01/12/2026."""
from datetime import date


def numero(valor, decimales=0):
    """1500000.5 -> '1.500.000,50' (punto para miles, coma para decimales)."""
    texto = f"{float(valor or 0):,.{decimales}f}"
    return texto.replace(",", "X").replace(".", ",").replace("X", ".")


def _decimales_justos(valor, decimales):
    """Si no se pide una cantidad fija, muestra centavos solo cuando los hay."""
    if decimales is not None:
        return decimales
    return 0 if round(float(valor or 0), 2).is_integer() else 2


def pesos(valor, decimales=None):
    """$ 1.500.000 (o $ 1.500.000,50 si tiene centavos)."""
    return f"$ {numero(valor, _decimales_justos(valor, decimales))}"


def dolares(valor, decimales=None):
    """US$ 1.250 (o US$ 1.250,50 si tiene centavos)."""
    return f"US$ {numero(valor, _decimales_justos(valor, decimales))}"


def fecha(valor):
    """'2026-12-01' o date(2026, 12, 1) -> '01/12/2026'. Si no es una fecha válida, la devuelve como vino."""
    if not valor:
        return ""
    try:
        d = valor if isinstance(valor, date) else date.fromisoformat(str(valor)[:10])
        return f"{d:%d/%m/%Y}"
    except ValueError:
        return str(valor)


def md(texto):
    """Prepara un texto con montos para mostrarlo con formato (st.markdown, st.success, títulos, etc.).
    Streamlit toma lo que queda entre dos signos $ como una fórmula matemática y lo desarma
    ("$ 50.000 · ganancia $ 14.000"). Con la barra invertida el $ se muestra normal.
    No usar en tablas, métricas ni PDF: ahí el $ ya se ve bien y la barra aparecería."""
    return str(texto).replace("\\$", "$").replace("$", "\\$")
