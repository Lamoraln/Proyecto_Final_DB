"""Pruebas del botón Publicar en tienda (Catálogo).

No llaman a Vercel: se sustituye urllib.request.urlopen por una respuesta falsa
y se comprueba que el disparador solo se usa con un rol autorizado y con la
variable configurada.
"""
import urllib.error

import pytest
from fastapi.testclient import TestClient

import catalogo

RUTA = "/api/catalogo/publicar-tienda"
DISPARADOR = "https://ejemplo.invalid/hook-publicar"


class RespuestaFalsa:
    def __init__(self):
        self.leida = False

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def read(self):
        self.leida = True
        return b""


@pytest.fixture
def cliente():
    return TestClient(catalogo.app)


@pytest.fixture
def llamadas(monkeypatch):
    registro = []

    def urlopen(peticion, timeout=None):
        registro.append((peticion.full_url, peticion.get_method()))
        return RespuestaFalsa()

    monkeypatch.setattr(catalogo.urllib.request, "urlopen", urlopen)
    return registro


def cabecera(emitir, rol, sede=1):
    return {"Authorization": f"Bearer {emitir(rol=rol, sede=sede)}"}


def test_sin_token_no_publica(cliente, llamadas, monkeypatch):
    monkeypatch.setenv("DEPLOY_HOOK_TIENDA", DISPARADOR)
    respuesta = cliente.post(RUTA)
    assert respuesta.status_code == 401
    assert llamadas == []


def test_rol_sin_permiso_no_publica(cliente, emitir_token, llamadas, monkeypatch):
    monkeypatch.setenv("DEPLOY_HOOK_TIENDA", DISPARADOR)
    respuesta = cliente.post(RUTA, headers=cabecera(emitir_token, "VENDEDOR"))
    assert respuesta.status_code == 403
    assert llamadas == []


def test_responsable_de_productos_publica(cliente, emitir_token, llamadas, monkeypatch):
    monkeypatch.setenv("DEPLOY_HOOK_TIENDA", DISPARADOR)
    respuesta = cliente.post(RUTA, headers=cabecera(emitir_token, catalogo_rol_productos()))
    assert respuesta.status_code == 202
    assert llamadas == [(DISPARADOR, "POST")]
    assert "mensaje" in respuesta.json()


def test_la_url_del_disparador_no_se_devuelve(cliente, emitir_token, llamadas, monkeypatch):
    monkeypatch.setenv("DEPLOY_HOOK_TIENDA", DISPARADOR)
    respuesta = cliente.post(RUTA, headers=cabecera(emitir_token, "ADMINISTRADOR"))
    assert DISPARADOR not in respuesta.text


def test_sin_configuracion_responde_503(cliente, emitir_token, llamadas, monkeypatch):
    monkeypatch.delenv("DEPLOY_HOOK_TIENDA", raising=False)
    respuesta = cliente.post(RUTA, headers=cabecera(emitir_token, "ADMINISTRADOR"))
    assert respuesta.status_code == 503, respuesta.text
    assert llamadas == []


def test_fallo_de_vercel_responde_502(cliente, emitir_token, monkeypatch):
    monkeypatch.setenv("DEPLOY_HOOK_TIENDA", DISPARADOR)

    def caida(peticion, timeout=None):
        raise urllib.error.URLError("sin conexión")

    monkeypatch.setattr(catalogo.urllib.request, "urlopen", caida)
    respuesta = cliente.post(RUTA, headers=cabecera(emitir_token, "ADMINISTRADOR"))
    assert respuesta.status_code == 502


def catalogo_rol_productos():
    return catalogo.RECURSOS["catalogo"]["productos"].rol
