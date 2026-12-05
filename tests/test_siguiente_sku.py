"""Pruebas de la sugerencia de SKU para un producto nuevo.

No necesitan PostgreSQL: se sustituye la consulta por el máximo simulado.
"""
import pytest
from fastapi.testclient import TestClient

import catalogo

RUTA = "/api/catalogo/productos/siguiente-sku"


@pytest.fixture
def cliente():
    return TestClient(catalogo.app)


def cabecera(emitir, rol):
    return {"Authorization": f"Bearer {emitir(rol=rol, sede=1)}"}


def simular_maximo(monkeypatch, mayor):
    monkeypatch.setattr(catalogo, "consultar", lambda *_a, **_k: [{"mayor": mayor}])


def test_sin_token_no_responde(cliente):
    assert cliente.get(RUTA).status_code == 401


def test_rol_sin_permiso_no_responde(cliente, emitir_token, monkeypatch):
    simular_maximo(monkeypatch, 81)
    respuesta = cliente.get(RUTA, headers=cabecera(emitir_token, "VENDEDOR"))
    assert respuesta.status_code == 403


def test_sugiere_el_siguiente_al_maximo(cliente, emitir_token, monkeypatch):
    simular_maximo(monkeypatch, 81)
    respuesta = cliente.get(RUTA, headers=cabecera(emitir_token, "ADMINISTRADOR"))
    assert respuesta.status_code == 200
    assert respuesta.json() == {"sku": "SKU-0082"}


def test_sin_productos_empieza_en_uno(cliente, emitir_token, monkeypatch):
    simular_maximo(monkeypatch, 0)
    respuesta = cliente.get(RUTA, headers=cabecera(emitir_token, "ADMINISTRADOR"))
    assert respuesta.json() == {"sku": "SKU-0001"}
