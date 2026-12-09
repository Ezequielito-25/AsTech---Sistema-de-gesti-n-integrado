"""Cierre de sesión por inactividad: el vigía se dibuja con la sesión iniciada y el login avisa por qué se cerró."""
from streamlit.testing.v1 import AppTest

from tests.ayuda import RAIZ, correr_pantalla

SECRETS_LOGIN = {"auth": {"usuario": "prueba", "salt": "00", "password_hash": "no-es-un-hash"}}


def _login(query=None):
    at = AppTest.from_string(f"import sys\nsys.path.insert(0, {str(RAIZ)!r})\n"
                             "from comun import auth\nauth.exigir_login()\n", default_timeout=60)
    at.secrets.update(SECRETS_LOGIN)
    for k, v in (query or {}).items():
        at.query_params[k] = v
    return at.run()


def test_el_vigia_cuenta_cada_vez_que_se_dibuja_la_pagina():
    at = correr_pantalla("from comun import autocierre\nautocierre.vigilar()")
    assert not at.exception
    assert at.session_state["_autocierre_corrida"] == 1
    at.run()
    assert at.session_state["_autocierre_corrida"] == 2


def test_login_avisa_que_se_cerro_por_inactividad_y_cuantos_formularios_guardo():
    at = _login({"salida": "inactividad", "guardados": "2"})
    assert not at.exception
    textos = [i.value for i in at.info]
    assert any("10 minutos sin uso" in t and "2 formularios" in t for t in textos), textos
    assert "salida" not in at.query_params and "guardados" not in at.query_params
    at.run()   # el aviso sigue a la vista aunque la pantalla se vuelva a dibujar
    assert any("10 minutos sin uso" in i.value for i in at.info)


def test_login_normal_no_muestra_el_aviso():
    at = _login()
    assert not at.exception
    assert not at.info


def test_la_app_completa_se_dibuja_con_el_vigia():
    at = AppTest.from_file(str(RAIZ / "app.py"), default_timeout=90)
    at.secrets.update(SECRETS_LOGIN)
    at.session_state["autenticado"] = True
    at.run()
    assert not at.exception
    assert at.session_state["_autocierre_corrida"] == 1
