"""Pruebas del reabastecimiento automático desde el centro de distribución."""

from contextlib import contextmanager

import pytest
from fastapi.testclient import TestClient

import inventario


SECRETO = "secreto-reabastecimiento-prueba"


class ConexionFalsa:
    """Simula una consulta de descuento de inventario."""

    def __init__(self, stock):
        self.stock = dict(stock)
        self.consultas = []

    def execute(self, consulta, parametros):
        self.consultas.append(consulta)

        clave = (
            parametros["sede"],
            parametros["alm"],
            parametros["prod"],
        )
        cantidad = parametros["cant"]
        disponible = self.stock.get(clave)

        if disponible is None or disponible < cantidad:
            self.resultado = None
        else:
            self.stock[clave] = disponible - cantidad
            self.resultado = {"id_producto": parametros["prod"]}

        return self

    def fetchone(self):
        return self.resultado


@pytest.fixture
def cliente():
    return TestClient(inventario.app)


@pytest.fixture
def preparar_reabastecimiento(monkeypatch):
    """Configura el secreto y una conexión simulada."""

    monkeypatch.setitem(inventario.db.config, "SECRETO_INTERNO", SECRETO)

    def instalar(stock):
        conexion = ConexionFalsa(stock)

        @contextmanager
        def conexion_falsa():
            yield conexion

        monkeypatch.setattr(inventario.db, "conexion", conexion_falsa)
        return conexion

    return instalar


def cabecera():
    return {"X-Servicio-Interno": SECRETO}


def cuerpo_reabastecimiento():
    return {
        "id_sede_cd": 4,
        "id_almacen_cd": 10,
        "id_sede_destino": 2,
        "id_almacen_destino": 20,
        "lineas": [
            {
                "id_producto": 15,
                "cantidad": 5,
            }
        ],
    }


def test_rechaza_mismo_almacen_como_origen_y_destino(
    cliente, preparar_reabastecimiento
):
    """No permite trasladar inventario al mismo almacén."""

    preparar_reabastecimiento({})

    datos = cuerpo_reabastecimiento()
    datos["id_almacen_destino"] = datos["id_almacen_cd"]

    respuesta = cliente.post(
        "/api/inventarios/interno/reabastecer",
        json=datos,
        headers=cabecera(),
    )

    assert respuesta.status_code == 400
    assert "mismo almacén" in respuesta.json()["detail"]


def test_rechaza_reabastecimiento_si_el_cd_no_tiene_stock(
    cliente, preparar_reabastecimiento
):
    """El traslado falla cuando el CD no tiene suficiente existencia."""

    conexion = preparar_reabastecimiento({
        (4, 10, 15): 3,
    })

    respuesta = cliente.post(
        "/api/inventarios/interno/reabastecer",
        json=cuerpo_reabastecimiento(),
        headers=cabecera(),
    )

    assert respuesta.status_code == 409
    assert "stock suficiente" in respuesta.json()["detail"]
    assert conexion.stock[(4, 10, 15)] == 3

    # No debe intentar insertar ni modificar el inventario de destino.
    assert len(conexion.consultas) == 1


@pytest.mark.parametrize(
    "cantidad",
    [0, -1],
)
def test_rechaza_cantidades_invalidas(
    cliente, preparar_reabastecimiento, cantidad
):
    """Las cantidades del traslado deben ser mayores que cero."""

    preparar_reabastecimiento({
        (4, 10, 15): 20,
    })

    datos = cuerpo_reabastecimiento()
    datos["lineas"][0]["cantidad"] = cantidad

    respuesta = cliente.post(
        "/api/inventarios/interno/reabastecer",
        json=datos,
        headers=cabecera(),
    )

    assert respuesta.status_code == 422
