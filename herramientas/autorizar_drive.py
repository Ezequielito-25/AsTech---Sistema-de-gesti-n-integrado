"""Autoriza al sistema a guardar copias en TU Google Drive. Se corre una sola vez, en tu PC.

Antes (una sola vez, unos 10 minutos), en https://console.cloud.google.com con tu cuenta de Google:
  1. Arriba, «Seleccionar proyecto» → «Proyecto nuevo» → nombre: Respaldos Gestion → Crear.
  2. Menú → «APIs y servicios» → «Biblioteca» → buscá «Google Drive API» → «Habilitar».
  3. «APIs y servicios» → «Pantalla de consentimiento de OAuth» (o «Google Auth Platform») → Comenzar:
     nombre de la app: Respaldos Gestion; correo: el tuyo; público: «Externo»; aceptar y crear.
  4. En «Público»: tocá «Publicar app» (pasarla a «En producción»). Si queda «En prueba», Google corta
     el permiso a los 7 días y las copias dejan de subirse.
  5. «Clientes» (o «Credenciales» → «Crear credenciales») → «ID de cliente de OAuth» → tipo «App de escritorio»
     → Crear → «Descargar JSON». Guardalo en esta carpeta (herramientas/), por ejemplo como cliente_google.json.
     Ese archivo NO se sube a GitHub (está en .gitignore).

Después, desde la carpeta del proyecto:
    py -3.14 herramientas/autorizar_drive.py herramientas/cliente_google.json

Se abre el navegador: elegí tu cuenta. Google va a decir que la app «no está verificada»: es normal (la app
es tuya). Tocá «Configuración avanzada» → «Ir a Respaldos Gestion» → «Continuar». El permiso es solo para los
archivos que crea el sistema: no ve el resto de tu Drive.

El script guarda las claves en .streamlit/secrets.toml (sección [drive]) sin mostrarlas, y sube una copia de
prueba. Después hay que copiar esa sección [drive] a los secrets de Streamlit Cloud y a los de GitHub.
"""
import base64
import hashlib
import http.server
import json
import secrets
import sys
import threading
import tomllib
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
from comun import drive  # noqa: E402

SECRETS = RAIZ / ".streamlit" / "secrets.toml"


def _leer_cliente(ruta):
    datos = json.loads(Path(ruta).read_text(encoding="utf-8"))
    c = datos.get("installed") or datos.get("web")
    if not c:
        sys.exit("Ese JSON no es un «ID de cliente de OAuth» de tipo «App de escritorio».")
    return c["client_id"], c["client_secret"]


def _pedir_codigo(client_id):
    """Abre el navegador y espera a que Google vuelva a esta PC con el código de autorización."""
    resultado = {}
    verificador = secrets.token_urlsafe(64)
    desafio = base64.urlsafe_b64encode(hashlib.sha256(verificador.encode()).digest()).rstrip(b"=").decode()
    estado = secrets.token_urlsafe(16)

    class Respuesta(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if q.get("state", [""])[0] == estado:
                resultado["codigo"] = q.get("code", [None])[0]
                resultado["error"] = q.get("error", [None])[0]
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            ok = resultado.get("codigo")
            self.wfile.write(("<h2>Listo, ya podés cerrar esta pestaña.</h2>" if ok else
                              "<h2>No se autorizó. Volvé a la consola.</h2>").encode())

        def log_message(self, *a):
            pass

    servidor = http.server.HTTPServer(("127.0.0.1", 0), Respuesta)
    redirect = f"http://127.0.0.1:{servidor.server_port}"
    url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({
        "client_id": client_id, "redirect_uri": redirect, "response_type": "code", "scope": drive.SCOPE,
        "access_type": "offline", "prompt": "consent", "state": estado,
        "code_challenge": desafio, "code_challenge_method": "S256"})
    hilo = threading.Thread(target=lambda: [servidor.handle_request() for _ in range(5) if "codigo" not in resultado], daemon=True)
    hilo.start()
    print("Abriendo el navegador para autorizar… (si no se abre, copiá este enlace en el navegador)")
    print(url)
    webbrowser.open(url)
    hilo.join(timeout=300)
    servidor.server_close()
    if not resultado.get("codigo"):
        sys.exit(f"No se recibió la autorización ({resultado.get('error') or 'tiempo agotado'}).")
    return resultado["codigo"], redirect, verificador


def _guardar_en_secrets(cred):
    texto = SECRETS.read_text(encoding="utf-8") if SECRETS.exists() else ""
    if "drive" in tomllib.loads(texto):
        # Sacar la sección [drive] anterior (hasta la próxima sección)
        lineas, dentro = [], False
        for linea in texto.splitlines():
            if linea.strip().startswith("["):
                dentro = linea.strip() == "[drive]"
            if not dentro:
                lineas.append(linea)
        texto = "\n".join(lineas)
    texto = texto.rstrip("\n") + "\n\n[drive]\n" + "".join(f'{k} = "{v}"\n' for k, v in cred.items())
    tomllib.loads(texto)   # que siga siendo un archivo válido
    SECRETS.write_text(texto, encoding="utf-8")


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    client_id, client_secret = _leer_cliente(sys.argv[1])
    codigo, redirect, verificador = _pedir_codigo(client_id)
    cuerpo = urllib.parse.urlencode({"code": codigo, "client_id": client_id, "client_secret": client_secret,
                                     "redirect_uri": redirect, "grant_type": "authorization_code",
                                     "code_verifier": verificador}).encode()
    with urllib.request.urlopen(urllib.request.Request(drive.TOKEN_URL, data=cuerpo), timeout=30) as r:
        tokens = json.load(r)
    if "refresh_token" not in tokens:
        sys.exit("Google no devolvió un permiso permanente. Quitá el acceso en myaccount.google.com/permissions "
                 "y volvé a correr este script.")
    cred = {"client_id": client_id, "client_secret": client_secret, "refresh_token": tokens["refresh_token"]}
    _guardar_en_secrets(cred)
    print("✅ Autorizado. Las claves quedaron en .streamlit/secrets.toml, sección [drive] (no se muestran acá).")

    print("Subiendo una copia de prueba…")
    r = drive.subir_respaldo("prueba", cred)
    print(f"✅ Copia subida a la carpeta «{drive.CARPETA}» de tu Drive: {r['archivo']} ({r['tamano'] // 1024} KB).")
    print("\nÚltimo paso: copiá la sección [drive] de .streamlit/secrets.toml a los secrets de Streamlit Cloud y")
    print("a los de GitHub (DRIVE_CLIENT_ID, DRIVE_CLIENT_SECRET y DRIVE_REFRESH_TOKEN).")


if __name__ == "__main__":
    main()
