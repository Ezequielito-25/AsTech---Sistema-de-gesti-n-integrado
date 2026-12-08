"""Ayudas para las pruebas (sin efectos al importarse)."""
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def correr_pantalla(codigo, estado=None, timeout=90):
    """Ejecuta un pedacito de pantalla con el simulador de Streamlit y lo devuelve ya corrido."""
    from streamlit.testing.v1 import AppTest
    script = f"import sys\nsys.path.insert(0, {str(RAIZ)!r})\n{codigo}\n"
    at = AppTest.from_string(script, default_timeout=timeout)
    for k, v in (estado or {}).items():
        at.session_state[k] = v
    return at.run()
