"""Copia en Google Drive (con un Google de mentira: no sale nada a internet), importar una copia y la tarea diaria."""
import json
from unittest import mock

import pytest

from tests.ayuda import correr_pantalla

CRED = {"client_id": "id", "client_secret": "secreto", "refresh_token": "permiso"}


@pytest.fixture(autouse=True)
def respaldos_en_el_esquema_de_prueba(base_de_prueba):
    """La función de respaldo se crea en el esquema de prueba y no se programa nada en pg_cron."""
    from comun import respaldos as rs
    with mock.patch.object(rs, "FUNCION", f'"{base_de_prueba}".hacer_respaldo'), \
         mock.patch.object(rs, "activar_automatico", return_value=None):
        rs.preparar.__wrapped__()
        yield


class GoogleFalso:
    """Imita las respuestas de Google Drive y anota lo que se le pidió."""

    def __init__(self, copias_previas=0):
        self.subidos, self.borrados, self.carpetas = [], [], []
        self.previas = [{"id": f"viejo{i}", "name": f"v{i}"} for i in range(copias_previas)]

    def __call__(self, metodo, url, token=None, cuerpo=None, tipo=None):
        if url.startswith("https://oauth2"):
            assert b"refresh_token=permiso" in cuerpo
            return {"access_token": "tok"}
        assert token == "tok"
        if metodo == "GET" and "vnd.google-apps.folder" in url:
            return {"files": [{"id": c} for c in self.carpetas]}
        if metodo == "POST" and "upload" not in url:
            self.carpetas.append("carpeta1")
            assert json.loads(cuerpo)["mimeType"].endswith("folder")
            return {"id": "carpeta1"}
        if metodo == "POST":
            self.subidos.append(cuerpo)
            return {"id": "nuevo", "name": "x", "size": len(cuerpo)}
        if metodo == "GET":
            return {"files": [{"id": "nuevo", "name": "x"}] + self.previas}
        if metodo == "DELETE":
            self.borrados.append(url.rsplit("/", 1)[-1])
            return {}
        raise AssertionError(f"pedido inesperado {metodo} {url}")


def _cargar_un_cliente():
    from astech import datos as db
    return db.agregar_cliente("Cliente de respaldo", "", "", "")


def test_comprimir_y_leer_una_copia():
    from comun import drive
    contenido = {"clientes": [{"id": 1, "nombre": "Ana"}], "pagos": []}
    assert drive.leer_archivo(drive.comprimir(contenido)) == contenido
    assert drive.leer_archivo(json.dumps(contenido).encode()) == contenido
    with pytest.raises(ValueError):
        drive.leer_archivo(b'{"clientes": 3}')


def test_subir_respaldo_crea_la_carpeta_sube_y_borra_las_viejas():
    from comun import drive
    _cargar_un_cliente()
    falso = GoogleFalso(copias_previas=drive.GUARDAR + 1)
    with mock.patch.object(drive, "_pedido", falso):
        r = drive.subir_respaldo("manual", CRED)
    assert falso.carpetas == ["carpeta1"]
    assert len(falso.subidos) == 1 and b"Cliente de respaldo" not in falso.subidos[0]   # va comprimido
    assert r["archivo"].startswith("respaldo_") and r["archivo"].endswith(".json.gz")
    assert r["borradas"] == 2 and falso.borrados == [f"viejo{drive.GUARDAR - 1}", f"viejo{drive.GUARDAR}"]
    ultima = drive.ultima_subida()
    assert ultima["archivo"] == r["archivo"] and ultima["origen"] == "manual"
    assert not drive.toca_copia()


def test_subir_sin_configurar_avisa():
    from comun import drive
    with mock.patch.object(drive, "credenciales", return_value=None), pytest.raises(drive.ErrorDrive):
        drive.subir_respaldo()


def test_importar_una_copia_y_restaurarla():
    from astech import datos as db
    from comun import drive
    from comun import respaldos as rs
    _cargar_un_cliente()
    copia = drive.leer_archivo(drive.comprimir(rs.datos(rs.hacer_respaldo())))
    db.agregar_cliente("Cargado después", "", "", "")
    nuevo = rs.importar(copia)
    assert next(r for r in rs.listar() if r["id"] == nuevo)["tipo"] == "importado"
    rs.restaurar(nuevo)
    nombres = [c["nombre"] for c in db.listar_clientes()]
    assert nombres == ["Cliente de respaldo"]


def test_tarea_diaria():
    from comun import drive
    from comun import respaldos as rs
    from herramientas import tarea_diaria
    with mock.patch.object(drive, "credenciales", return_value=None):
        assert tarea_diaria.main() == 1              # todavía no hay respaldo automático
        rs.hacer_respaldo("automatico")
        assert tarea_diaria.main() == 0
    falso = GoogleFalso()
    with mock.patch.object(drive, "credenciales", return_value=CRED), mock.patch.object(drive, "_pedido", falso):
        assert tarea_diaria.main() == 0              # primera vez: sube
        assert tarea_diaria.main() == 0              # ya está al día: no sube otra
    assert len(falso.subidos) == 1


@pytest.mark.parametrize("configurado", [False, True])
def test_pantalla_respaldos(configurado):
    codigo = ("from unittest import mock\nfrom comun import drive, respaldos as rs, pantalla_respaldos\n"
              f"with mock.patch.object(drive, 'credenciales', return_value={CRED if configurado else None!r}), "
              "mock.patch.object(rs, 'activar_automatico', return_value=None), "
              "mock.patch.object(rs, 'estado_automatico', return_value={'activo': True, 'ultima_ejecucion': None, "
              "'resultado': None, 'error': None}):\n    pantalla_respaldos.render()")
    at = correr_pantalla(codigo)
    assert not at.exception
    textos = " ".join(m.value for m in at.markdown)
    assert ("Copia en Google Drive" in textos) and (("sin configurar" in textos) != configurado)
