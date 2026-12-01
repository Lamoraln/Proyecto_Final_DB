"""Pruebas de los endpoints públicos de la tienda en Catálogo.

No necesitan PostgreSQL: se sustituye db.consultar por respuestas simuladas
y se comprueba que los endpoints son públicos (sin token) y bien formados.
"""
import pytest
from fastapi.testclient import TestClient

import catalogo


@pytest.fixture
def cliente():
    return TestClient(catalogo.app)


@pytest.fixture
def base(monkeypatch):
    """Captura la consulta y los parámetros, y devuelve filas fijadas."""
    estado = {"filas": [], "consulta": None, "parametros": None}

    def consultar(consulta, parametros=None):
        estado["consulta"] = consulta
        estado["parametros"] = parametros
        filas = estado["filas"]
        return filas(consulta) if callable(filas) else filas

    monkeypatch.setattr(catalogo, "consultar", consultar)
    return estado


def test_cobertura_ordenada_por_prioridad_y_sin_token(cliente, base):
    base["filas"] = [
        {"ciudad": "Bogota", "zona": None, "id_sede": 1, "prioridad": 1,
         "sede": "Sede Norte", "tipo_sede": "VENTA"},
        {"ciudad": "Bogota", "zona": None, "id_sede": 4, "prioridad": 3,
         "sede": "Centro de Distribucion", "tipo_sede": "DISTRIBUCION"},
    ]
    respuesta = cliente.get("/api/catalogo/tienda/cobertura", params={"ciudad": "Bogota"})

    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert [fila["prioridad"] for fila in cuerpo] == [1, 3]
    # El parámetro se pasa saneado (sin espacios) a la consulta.
    assert base["parametros"] == ("Bogota",)


def test_cobertura_ciudad_inexistente_responde_404(cliente, base):
    base["filas"] = []
    respuesta = cliente.get("/api/catalogo/tienda/cobertura", params={"ciudad": "Narnia"})
    assert respuesta.status_code == 404


def test_cobertura_exige_parametro_ciudad(cliente, base):
    assert cliente.get("/api/catalogo/tienda/cobertura").status_code == 422


def test_cobertura_rechaza_ciudad_vacia(cliente, base):
    assert cliente.get("/api/catalogo/tienda/cobertura", params={"ciudad": ""}).status_code == 422


def test_productos_sin_filtro_pasa_categoria_nula(cliente, base):
    base["filas"] = [{"id_producto": 1, "nombre": "Computador 001", "precio_lista": 9250.0}]
    respuesta = cliente.get("/api/catalogo/tienda/productos")
    assert respuesta.status_code == 200
    assert base["parametros"] == {"categoria": None}


def test_productos_con_filtro_de_categoria(cliente, base):
    base["filas"] = []
    cliente.get("/api/catalogo/tienda/productos", params={"categoria": 2})
    assert base["parametros"] == {"categoria": 2}


def test_producto_por_id_inexistente_responde_404(cliente, base):
    base["filas"] = []
    assert cliente.get("/api/catalogo/tienda/producto/999").status_code == 404


def test_producto_por_id_existente(cliente, base):
    base["filas"] = [{"id_producto": 1, "nombre": "Computador 001", "precio_lista": 9250.0}]
    respuesta = cliente.get("/api/catalogo/tienda/producto/1")
    assert respuesta.status_code == 200
    assert respuesta.json()["id_producto"] == 1


def test_ciudades_y_categorias_son_publicas(cliente, base):
    base["filas"] = [{"ciudad": "Bogota"}]
    assert cliente.get("/api/catalogo/tienda/ciudades").status_code == 200
    base["filas"] = [{"id_categoria": 1, "nombre": "Tecnologia", "disponibles": 16}]
    assert cliente.get("/api/catalogo/tienda/categorias").status_code == 200
