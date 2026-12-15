"""Pruebas automáticas. Corren contra la base real de Supabase, pero en un ESQUEMA APARTE que se crea al
empezar y se borra al terminar: los datos reales nunca se tocan.

Cómo correrlas (desde la carpeta del proyecto):   python -m pytest
"""
import os
import sys
import tomllib
import uuid
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

# Esquema de prueba: se configura ANTES de importar los sistemas (el pool de conexiones lo lee al crearse)
ESQUEMA = os.environ.setdefault("DB_ESQUEMA", f"pruebas_{uuid.uuid4().hex[:10]}")
assert ESQUEMA.startswith("pruebas_"), "DB_ESQUEMA tiene que empezar con pruebas_"
if not os.environ.get("DATABASE_URL"):
    secretos = RAIZ / ".streamlit" / "secrets.toml"
    os.environ["DATABASE_URL"] = tomllib.loads(secretos.read_text(encoding="utf-8"))["db"]["url"]

import psycopg  # noqa: E402

def _crear_esquema():
    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as c:
        c.execute(f'CREATE SCHEMA "{ESQUEMA}"')


def _borrar_esquema():
    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as c:
        c.execute(f'DROP SCHEMA IF EXISTS "{ESQUEMA}" CASCADE')


@pytest.fixture(scope="session", autouse=True)
def base_de_prueba():
    _crear_esquema()
    try:
        from amway import datos as adb
        from amway import recompra
        from astech import datos as atdb
        from comun.db import conectar
        from finanzas import datos as fdb

        # Seguridad: confirmar que las conexiones apuntan al esquema de prueba antes de crear nada
        con = conectar()
        actual = con.execute("SELECT current_schema() AS e").fetchone()["e"]
        con.close()
        assert actual == ESQUEMA, f"Las pruebas no están aisladas (esquema actual: {actual})"

        atdb.crear_tablas()
        fdb.crear_tablas()
        adb.crear_tablas()
        adb.crear_tabla_metas()
        recompra.crear_tablas()
        yield ESQUEMA
    finally:
        try:
            from comun import db
            if db._pool is not None:
                db._pool.close()
                db._pool = None
        finally:
            _borrar_esquema()   # siempre, aunque lo anterior falle (por ejemplo, si falta una librería)


@pytest.fixture(autouse=True)
def tablas_vacias(base_de_prueba):
    """Cada prueba arranca con todas las tablas vacías."""
    from comun.db import conectar
    con = conectar()
    tablas = [f["t"] for f in con.execute(
        "SELECT tablename AS t FROM pg_tables WHERE schemaname = current_schema()").fetchall()]
    # Nunca vaciar tablas fuera del esquema de prueba
    assert con.execute("SELECT current_schema() AS e").fetchone()["e"] == ESQUEMA
    if tablas:
        con.execute(f"TRUNCATE {', '.join(tablas)} RESTART IDENTITY CASCADE")
        con.commit()
    con.close()
    import streamlit as st
    st.cache_data.clear()
    yield


@pytest.fixture
def cliente_astech():
    from astech import datos as db
    return db.agregar_cliente("Ana Gómez", "2914005566", "", "")
