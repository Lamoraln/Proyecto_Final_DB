"""Pruebas de los movimientos internos de stock en Inventarios.

Simulan la conexión a PostgreSQL con un cursor falso que imita el
comportamiento de UPDATE ... RETURNING: devuelve una fila si hay stock y
None si no. Verifican el secreto interno, el descuento atómico por sede, el
rechazo por stock insuficiente y la compensación.
"""
from contextlib import contextmanager

import pytest
from fastapi.testclient import TestClient

import inventario

SECRETO = "secreto-de-prueba"


class ConexionFalsa:
    """Imita psycopg: execute(...).fetchone() según el stock disponible."""

    def __init__(self, stock):
        # stock: dict (sede, almacen, producto) -> existencia disponible
        self.stock = dict(stock)
        self.operaciones = []

    def execute(self, consulta, parametros):
        cant = parametros["cant"]
        clave = (parametros["sede"], parametros["alm"], parametros["prod"])
        resta = "existencia_actual - %(cant)s" in consulta
        actual = self.stock.get(clave)
        if resta:
            if actual is None or actual < cant:
                self._resultado = None
            else:
                self.stock[clave] = actual - cant
                self._resultado = {"id_producto": parametros["prod"],
                                   "existencia": self.stock[clave]}
        else:  # compensación: suma
            if actual is None:
                self._resultado = None
            else:
                self.stock[clave] = actual + cant
                self._resultado = {"id_producto": parametros["prod"],
                                   "existencia": self.stock[clave]}
        self.operaciones.append((clave, cant, resta))
        return self

    def fetchone(self):
        return self._resultado


@pytest.fixture
def cliente():
    return TestClient(inventario.app)


@pytest.fixture
def con_stock(monkeypatch):
    """Instala un secreto conocido y una conexión con el stock indicado."""
    monkeypatch.setitem(inventario.db.config, "SECRETO_INTERNO", SECRETO)

    def instalar(stock):
        conexion = ConexionFalsa(stock)

        @contextmanager
        def conexion_ctx():
            yield conexion

        monkeypatch.setattr(inventario.db, "conexion", conexion_ctx)
        return conexion

    return instalar


def cabecera(secreto=SECRETO):
    return {"X-Servicio-Interno": secreto}


def test_descuento_sin_secreto_responde_401(cliente, con_stock):
    con_stock({})
    cuerpo = {"id_sede": 1, "lineas": [{"id_almacen": 1, "id_producto": 1, "cantidad": 1}]}
    assert cliente.post("/api/inventarios/interno/descontar", json=cuerpo).status_code == 401


def test_descuento_con_secreto_erroneo_responde_401(cliente, con_stock):
    con_stock({(1, 1, 1): 10})
    cuerpo = {"id_sede": 1, "lineas": [{"id_almacen": 1, "id_producto": 1, "cantidad": 1}]}
    r = cliente.post("/api/inventarios/interno/descontar", json=cuerpo,
                     headers=cabecera("mal"))
    assert r.status_code == 401


def test_descuento_con_stock_suficiente(cliente, con_stock):
    conexion = con_stock({(1, 1, 1): 10, (1, 1, 2): 5})
    cuerpo = {"id_sede": 1, "lineas": [
        {"id_almacen": 1, "id_producto": 1, "cantidad": 3},
        {"id_almacen": 1, "id_producto": 2, "cantidad": 5},
    ]}
    r = cliente.post("/api/inventarios/interno/descontar", json=cuerpo, headers=cabecera())
    assert r.status_code == 200
    assert conexion.stock[(1, 1, 1)] == 7
    assert conexion.stock[(1, 1, 2)] == 0


def test_descuento_insuficiente_responde_409(cliente, con_stock):
    conexion = con_stock({(1, 1, 1): 2})
    cuerpo = {"id_sede": 1, "lineas": [{"id_almacen": 1, "id_producto": 1, "cantidad": 5}]}
    r = cliente.post("/api/inventarios/interno/descontar", json=cuerpo, headers=cabecera())
    assert r.status_code == 409


def test_compensacion_devuelve_existencias(cliente, con_stock):
    conexion = con_stock({(1, 1, 1): 7})
    cuerpo = {"id_sede": 1, "lineas": [{"id_almacen": 1, "id_producto": 1, "cantidad": 3}]}
    r = cliente.post("/api/inventarios/interno/compensar", json=cuerpo, headers=cabecera())
    assert r.status_code == 200
    assert conexion.stock[(1, 1, 1)] == 10


def test_compensacion_registro_inexistente_responde_404(cliente, con_stock):
    con_stock({})
    cuerpo = {"id_sede": 9, "lineas": [{"id_almacen": 9, "id_producto": 9, "cantidad": 1}]}
    r = cliente.post("/api/inventarios/interno/compensar", json=cuerpo, headers=cabecera())
    assert r.status_code == 404


def test_descuento_rechaza_cantidad_no_positiva(cliente, con_stock):
    con_stock({(1, 1, 1): 10})
    cuerpo = {"id_sede": 1, "lineas": [{"id_almacen": 1, "id_producto": 1, "cantidad": 0}]}
    r = cliente.post("/api/inventarios/interno/descontar", json=cuerpo, headers=cabecera())
    assert r.status_code == 422
