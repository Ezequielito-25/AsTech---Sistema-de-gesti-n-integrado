"""Conexión a la base (PostgreSQL en Supabase), compartida por los tres sistemas.

La cadena de conexión sale de la variable de entorno DATABASE_URL o de los secretos de Streamlit ([db] url = "...").
"""
import atexit
import functools
import os
import re
import threading
import time
import unicodedata

from psycopg.pq import TransactionStatus
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool, PoolTimeout

# Conexiones abiertas que se reutilizan. Abrir una conexión nueva a Supabase tarda bastante
# (está lejos), así que se abren pocas y se van prestando a cada consulta.
POOL_MIN = 1
POOL_MAX = 4
# Si una conexión estuvo quieta más de esto, se verifica que siga viva antes de usarla
SEGUNDOS_SIN_VERIFICAR = 30


def _cadena_conexion():
    url = os.environ.get("DATABASE_URL")
    if not url:
        try:
            import streamlit as st
            url = st.secrets["db"]["url"]
        except Exception:
            url = None
    if not url:
        raise RuntimeError('Falta la cadena de conexión a la base: cargala en los secretos como [db] url = "..."')
    return url


def _configurar_esquema(conexion):
    """Solo para las pruebas automáticas: con DB_ESQUEMA, todas las tablas se leen y crean en ese esquema
    aparte (las pruebas lo crean y lo borran al terminar), sin tocar los datos reales."""
    esquema = os.environ.get("DB_ESQUEMA")
    if esquema:
        conexion.execute(f'SET search_path TO "{esquema}"')


_pool = None
_pool_lock = threading.Lock()
_ultimo_uso = {}  # id(conexión) -> momento en que se devolvió al pool


def _verificar(conexion):
    """Antes de prestar una conexión que estuvo quieta un rato, comprueba que el servidor no la haya cerrado."""
    if time.monotonic() - _ultimo_uso.get(id(conexion), 0) > SEGUNDOS_SIN_VERIFICAR:
        ConnectionPool.check_connection(conexion)


def _obtener_pool():
    global _pool
    if _pool is None:
        with _pool_lock:
            if _pool is None:
                _pool = ConnectionPool(
                    _cadena_conexion(), min_size=POOL_MIN, max_size=POOL_MAX,
                    kwargs={"row_factory": dict_row, "autocommit": True}, check=_verificar,
                    configure=_configurar_esquema if os.environ.get("DB_ESQUEMA") else None,
                    max_idle=300, timeout=20, name="gestion", open=True,
                )
                atexit.register(_pool.close)  # al terminar un script, cierra las conexiones prolijamente
    return _pool


class SinConexion(RuntimeError):
    """La base no respondió a tiempo. El mensaje dice el motivo real (sin la contraseña)."""


def _motivo_sin_conexion():
    """Intenta una conexión directa (fuera del pool) para averiguar por qué no hay conexión."""
    import psycopg
    from urllib.parse import urlsplit
    url = _cadena_conexion()
    estado = _pool.get_stats() if _pool else {}
    try:
        with psycopg.connect(url, connect_timeout=5) as c:
            c.execute("SELECT 1")
        motivo = "la base responde, pero todas las conexiones del sistema estaban ocupadas"
    except Exception as e:
        motivo = f"{type(e).__name__}: {e}".strip()
        clave = urlsplit(url).password
        if clave:
            motivo = motivo.replace(clave, "***")
    return f"{motivo} | pool: {estado}"


def _es_lectura(sql):
    """True si la consulta solo lee (SELECT / WITH), sin contar comentarios del principio."""
    for linea in sql.lstrip().splitlines():
        linea = linea.strip()
        if linea and not linea.startswith("--"):
            return linea.split(None, 1)[0].upper() in ("SELECT", "WITH")
    return True


class _Conexion:
    """Envoltorio fino sobre psycopg: acepta '?' como marcador (como en SQLite) y devuelve filas tipo dict.
    close() no cierra la conexión: la devuelve al pool para la próxima consulta.

    Velocidad: Supabase está en EE.UU. y cada ida y vuelta tarda ~0,25 s. Las lecturas van directo
    (1 ida y vuelta). Las escrituras abren una transacción (BEGIN) y quedan firmes recién con commit():
    si algo falla a mitad de camino, nada queda guardado a medias."""

    def __init__(self, espera=None):
        self._c = None
        self._pool = _obtener_pool()
        try:
            self._c = self._pool.getconn(timeout=espera)
        except PoolTimeout:
            raise SinConexion(_motivo_sin_conexion()) from None

    def _en_transaccion(self):
        return self._c.info.transaction_status != TransactionStatus.IDLE

    def execute(self, sql, params=None):
        if not self._en_transaccion() and not _es_lectura(sql):
            self._c.execute("BEGIN")
        return self._c.execute(sql.replace("?", "%s"), params or None)

    def executemany(self, sql, filas):
        """La misma escritura para muchas filas, enviadas juntas (mucho más rápido que una por una)."""
        filas = list(filas)
        if not filas:
            return
        if not self._en_transaccion():
            self._c.execute("BEGIN")
        with self._c.cursor() as cur:
            cur.executemany(sql.replace("?", "%s"), filas)

    def commit(self):
        if self._en_transaccion():
            self._c.execute("COMMIT")

    def rollback(self):
        if self._en_transaccion():
            self._c.execute("ROLLBACK")

    def close(self):
        if self._c is None:
            return
        c = self._c
        try:
            # Una escritura que no llegó al commit (por un error) se descarta
            if self._en_transaccion():
                c.execute("ROLLBACK")
        except Exception:
            pass
        self._c = None
        _ultimo_uso[id(c)] = time.monotonic()
        self._pool.putconn(c)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def __del__(self):
        # Red de seguridad: si una función falla antes de llamar a close(), la conexión vuelve igual al pool
        try:
            self.close()
        except Exception:
            pass


def conectar(espera=None):
    """`espera`: segundos máximos para conseguir conexión (por defecto, los del pool)."""
    return _Conexion(espera)


def una_vez(funcion):
    """Ejecuta la función solo la primera vez que se llama (mientras la app siga abierta).
    Sirve para no revisar/crear las tablas en cada clic. Si falla, se reintenta la próxima vez."""
    hecho = False
    lock = threading.Lock()

    @functools.wraps(funcion)
    def envoltura():
        nonlocal hecho
        if hecho:
            return
        with lock:
            if not hecho:
                funcion()
                hecho = True

    return envoltura


# ---------------------------------------------------------------- AYUDAS PARA BÚSQUEDAS
def normalizar(texto):
    """Pasa a minúsculas y quita acentos, para que 'lópez' encuentre 'Lopez'."""
    texto = unicodedata.normalize("NFD", str(texto or ""))
    return "".join(c for c in texto if unicodedata.category(c) != "Mn").lower()


def digitos(texto):
    """Deja solo los números (para comparar teléfonos escritos con espacios o guiones)."""
    return re.sub(r"\D", "", str(texto or ""))
