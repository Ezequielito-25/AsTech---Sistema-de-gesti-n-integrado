"""Copia de los respaldos en Google Drive, fuera de Supabase: si algo le pasara a la base, la copia sigue en tu Drive.

- Usa el permiso más chico de Google ("drive.file"): el sistema solo ve y toca los archivos que él mismo creó,
  nunca el resto de tu Drive.
- Cada copia es el respaldo completo (las mismas tablas que los respaldos de la base) en JSON comprimido (.json.gz).
  Se guardan las últimas GUARDAR copias en la carpeta CARPETA.
- La subida la hace una tarea de GitHub una vez por semana (herramientas/tarea_diaria.py), o vos con el botón
  de la sección Respaldos.
- Las claves salen de los secrets ([drive] client_id, client_secret, refresh_token) o de las variables de
  entorno DRIVE_CLIENT_ID, DRIVE_CLIENT_SECRET y DRIVE_REFRESH_TOKEN. Se generan una sola vez con
  herramientas/autorizar_drive.py.
"""
import gzip
import json
import os
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone

from comun.db import conectar, una_vez

SCOPE = "https://www.googleapis.com/auth/drive.file"
CARPETA = "Respaldos Gestión (AsTech-Finanzas-Amway)"
GUARDAR = 12
DIAS_ENTRE_COPIAS = 7
HORA_AR = timezone(timedelta(hours=-3))
TOKEN_URL = "https://oauth2.googleapis.com/token"
API = "https://www.googleapis.com/drive/v3/files"
SUBIDA = "https://www.googleapis.com/upload/drive/v3/files"
TIPO_CARPETA = "application/vnd.google-apps.folder"


class ErrorDrive(RuntimeError):
    """Google respondió con un error (el mensaje no incluye ninguna clave)."""


def credenciales():
    """{"client_id", "client_secret", "refresh_token"} o None si Drive no está configurado."""
    env = {k: os.environ.get(f"DRIVE_{k.upper()}") for k in ("client_id", "client_secret", "refresh_token")}
    if all(env.values()):
        return env
    try:
        import streamlit as st
        d = st.secrets["drive"]
        cred = {k: str(d[k]) for k in ("client_id", "client_secret", "refresh_token")}
        return cred if all(cred.values()) else None
    except Exception:
        return None


def _pedido(metodo, url, token=None, cuerpo=None, tipo=None):
    cabeceras = {"User-Agent": "gestion-respaldos"}
    if token:
        cabeceras["Authorization"] = f"Bearer {token}"
    if tipo:
        cabeceras["Content-Type"] = tipo
    req = urllib.request.Request(url, data=cuerpo, method=metodo, headers=cabeceras)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            datos = r.read()
    except urllib.error.HTTPError as e:
        try:
            detalle = json.loads(e.read() or b"{}")
            detalle = detalle.get("error_description") or (detalle.get("error") or {}).get("message") or detalle.get("error")
        except Exception:
            detalle = ""
        raise ErrorDrive(f"Google respondió {e.code}: {detalle or e.reason}") from None
    except urllib.error.URLError as e:
        raise ErrorDrive(f"No se pudo conectar con Google: {e.reason}") from None
    return json.loads(datos) if datos else {}


def token_de_acceso(cred):
    """Cambia el refresh_token (permanente) por un token de acceso de una hora."""
    cuerpo = urllib.parse.urlencode({**{k: cred[k] for k in ("client_id", "client_secret", "refresh_token")},
                                     "grant_type": "refresh_token"}).encode()
    r = _pedido("POST", TOKEN_URL, cuerpo=cuerpo, tipo="application/x-www-form-urlencoded")
    if "access_token" not in r:
        raise ErrorDrive("Google no devolvió el permiso: volvé a correr herramientas/autorizar_drive.py.")
    return r["access_token"]


def _buscar(token, q, campos="files(id,name,createdTime,size)"):
    url = f"{API}?" + urllib.parse.urlencode({"q": q, "fields": campos, "orderBy": "createdTime desc",
                                               "pageSize": 200, "spaces": "drive"})
    return _pedido("GET", url, token).get("files", [])


def carpeta(token):
    """Id de la carpeta de respaldos (la crea la primera vez)."""
    nombre = CARPETA.replace("'", "\\'")
    hallada = _buscar(token, f"name = '{nombre}' and mimeType = '{TIPO_CARPETA}' and trashed = false", "files(id)")
    if hallada:
        return hallada[0]["id"]
    cuerpo = json.dumps({"name": CARPETA, "mimeType": TIPO_CARPETA}).encode()
    return _pedido("POST", f"{API}?fields=id", token, cuerpo, "application/json")["id"]


def subir_archivo(token, carpeta_id, nombre, contenido, tipo="application/gzip"):
    """Sube un archivo (subida multipart: datos y contenido en un solo pedido). Devuelve {id, name, size}."""
    limite = f"limite_{uuid.uuid4().hex}"
    meta = json.dumps({"name": nombre, "parents": [carpeta_id]}).encode()
    cuerpo = (f"--{limite}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n".encode() + meta
              + f"\r\n--{limite}\r\nContent-Type: {tipo}\r\n\r\n".encode() + contenido
              + f"\r\n--{limite}--\r\n".encode())
    return _pedido("POST", f"{SUBIDA}?uploadType=multipart&fields=id,name,size", token, cuerpo,
                   f"multipart/related; boundary={limite}")


def copias(token, carpeta_id):
    """Copias en la carpeta, de la más nueva a la más vieja."""
    return _buscar(token, f"'{carpeta_id}' in parents and trashed = false")


def borrar_viejas(token, carpeta_id, guardar=GUARDAR):
    viejas = copias(token, carpeta_id)[guardar:]
    for f in viejas:
        _pedido("DELETE", f"{API}/{f['id']}", token)
    return len(viejas)


def comprimir(contenido):
    return gzip.compress(json.dumps(contenido, ensure_ascii=False, default=str).encode("utf-8"), mtime=0)


def leer_archivo(datos):
    """Lee una copia descargada (.json.gz o .json) y devuelve {tabla: [filas]}."""
    if datos[:2] == b"\x1f\x8b":
        datos = gzip.decompress(datos)
    contenido = json.loads(datos.decode("utf-8"))
    if not isinstance(contenido, dict) or not all(isinstance(v, list) for v in contenido.values()):
        raise ValueError("El archivo no es una copia de respaldo del sistema.")
    return contenido


# ---- Registro de subidas (en la base, para mostrar en la app cuándo fue la última)

@una_vez
def preparar():
    con = conectar()
    con.execute("""CREATE TABLE IF NOT EXISTS drive_subidas (
                       id INTEGER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
                       creado TIMESTAMPTZ NOT NULL DEFAULT now(),
                       archivo TEXT NOT NULL, tamano INTEGER NOT NULL DEFAULT 0,
                       respaldo_id INTEGER, origen TEXT NOT NULL DEFAULT 'manual')""")
    con.commit()
    con.close()


def ultima_subida():
    preparar()
    con = conectar()
    fila = con.execute("SELECT * FROM drive_subidas ORDER BY creado DESC LIMIT 1").fetchone()
    con.close()
    return {**dict(fila), "creado": fila["creado"].astimezone(HORA_AR)} if fila else None


def toca_copia(ahora=None):
    """True si pasaron DIAS_ENTRE_COPIAS (menos unas horas de margen) desde la última copia en Drive."""
    ultima = ultima_subida()
    ahora = ahora or datetime.now(HORA_AR)
    return ultima is None or ahora - ultima["creado"] >= timedelta(days=DIAS_ENTRE_COPIAS, hours=-6)


def subir_respaldo(origen="manual", cred=None):
    """Sube a Drive el respaldo más reciente (si tiene más de un día, hace uno nuevo antes).
    Devuelve {"archivo", "tamano", "respaldo_id", "borradas"}."""
    from comun import respaldos as rs
    cred = cred or credenciales()
    if not cred:
        raise ErrorDrive("Google Drive no está configurado.")
    preparar()
    rs.preparar()
    lista = rs.listar()
    reciente = lista[0] if lista and datetime.now(HORA_AR) - lista[0]["creado"] < timedelta(hours=30) else None
    respaldo_id = reciente["id"] if reciente else rs.hacer_respaldo("automatico")
    creado = reciente["creado"] if reciente else datetime.now(HORA_AR)
    contenido = comprimir(rs.datos(respaldo_id))
    nombre = f"respaldo_{creado:%Y-%m-%d_%H%M}.json.gz"

    token = token_de_acceso(cred)
    destino = carpeta(token)
    subir_archivo(token, destino, nombre, contenido)
    borradas = borrar_viejas(token, destino)

    con = conectar()
    con.execute("INSERT INTO drive_subidas (archivo, tamano, respaldo_id, origen) VALUES (?, ?, ?, ?)",
                (nombre, len(contenido), respaldo_id, origen))
    con.execute("DELETE FROM drive_subidas WHERE id NOT IN (SELECT id FROM drive_subidas ORDER BY creado DESC LIMIT 100)")
    con.commit()
    con.close()
    return {"archivo": nombre, "tamano": len(contenido), "respaldo_id": respaldo_id, "borradas": borradas}
