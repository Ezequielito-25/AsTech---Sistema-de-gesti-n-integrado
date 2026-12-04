"""Estilo de las tablas: fondo pastel suave con renglones alternados, del color de cada sistema
(AsTech celeste, Finanzas lavanda, Amway verde menta), y números con formato argentino.

Se aplica a todas las tablas de solo lectura (st.dataframe). Las tablas editables
(st.data_editor) toman el encabezado y el borde pastel del tema (.streamlit/config.toml).
"""
import math
import re
from datetime import date, datetime

import pandas as pd
import streamlit as st
from streamlit.delta_generator import DeltaGenerator

from comun.formato import numero

# (renglón claro, renglón un poco más marcado)
TONOS = {
    "astech": ("#F7FAFF", "#EAF2FF"),
    "finanzas": ("#FBF8FF", "#F1EAFF"),
    "amway": ("#F6FCF8", "#E6F6EC"),
    None: ("#FAFBFD", "#EEF1F7"),
}
TEXTO = "#2C2C3A"
MAX_CELDAS = 30_000          # tablas enormes se muestran sin pintar (más rápido)

# Columnas con números que no llevan punto de miles (2026, no 2.026)
_SIN_MILES = re.compile(r"año|n°|nº|^#|c[oó]digo|^id$|tel[eé]fono|dni|cuit|pedido|cp$", re.I)

_original_dataframe = DeltaGenerator.dataframe


def _formateador(columna):
    sin_miles = bool(_SIN_MILES.search(str(columna)))

    def formatear(v):
        if v is None or (isinstance(v, float) and math.isnan(v)) or v is pd.NaT:
            return ""
        if isinstance(v, bool):
            return "Sí" if v else "No"
        if isinstance(v, (int,)) or (hasattr(v, "is_integer") and isinstance(v, float) and v.is_integer()):
            return str(int(v)) if sin_miles else numero(v, 0)
        if isinstance(v, float):
            return numero(v, 2)
        if isinstance(v, datetime):
            return f"{v:%d/%m/%Y %H:%M}" if (v.hour or v.minute) else f"{v:%d/%m/%Y}"
        if isinstance(v, date):
            return f"{v:%d/%m/%Y}"
        return str(v)
    return formatear


def _tonos():
    return TONOS.get(st.session_state.get("sistema"), TONOS[None])


def estilizar(df):
    """Devuelve el DataFrame con estilo pastel (pandas Styler). Si no conviene, lo devuelve igual."""
    if not isinstance(df, pd.DataFrame) or df.empty or df.size > MAX_CELDAS:
        return df
    if not df.columns.is_unique or not df.index.is_unique:
        return df
    claro, marcado = _tonos()

    estilos = pd.DataFrame(
        [[f"background-color: {marcado if i % 2 else claro}; color: {TEXTO}"] * df.shape[1] for i in range(len(df))],
        index=df.index, columns=df.columns)
    styler = df.style.apply(lambda _: estilos, axis=None)
    columnas_bool = [c for c in df.columns if df[c].dtype == bool]
    styler = styler.format({c: _formateador(c) for c in df.columns if c not in columnas_bool})
    return styler


def _dataframe(self, data=None, *args, **kwargs):
    try:
        data = estilizar(data)
    except Exception:
        pass   # el estilo nunca debe impedir mostrar la tabla
    return _original_dataframe(self, data, *args, **kwargs)


def activar():
    """Reemplaza st.dataframe (y columna.dataframe, etc.) por la versión con estilo."""
    if DeltaGenerator.dataframe is not _dataframe:
        DeltaGenerator.dataframe = _dataframe
        st.dataframe = lambda *args, **kwargs: _dataframe(st._main, *args, **kwargs)
