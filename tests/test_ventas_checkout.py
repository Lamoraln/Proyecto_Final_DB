"""Pruebas del orquestador de checkout en Ventas.

Las llamadas a Catálogo, Inventarios y Pago se sustituyen por funciones
simuladas del propio módulo; la conexión a PostgreSQL se reemplaza por un
registrador en memoria. Verifican la asignación por sede, el pedido dividido,
la compensación ante pago rechazado y el no-descuento parcial.
"""
from contextlib import contextmanager

import pytest
from fastapi.testclient import TestClient

import ventas


# --- conexión falsa que registra los INSERT y simula max(id_pedido) ---
class ConexionFalsa:
    def __init__(self, maximos=None):
        self.maximos = maximos or {}
        self.inserts = []

    def execute(self, consulta, parametros=None):
        self._fila = None
        if "max(id_pedido)" in consulta:
            sede = parametros[0]
            self._fila = {"n": self.maximos.get(sede, 100) + 1}
        else:
            self.inserts.append((consulta, parametros))
        return self

    def fetchone(self):
        return self._fila


@pytest.fixture
def cliente():
    return TestClient(ventas.app)


@pytest.fixture
def escenario(monkeypatch):
    """Configura stock por sede, cobertura, precios y el resultado de pago."""
    estado = {
        "cobertura": [{"id_sede": 1, "prioridad": 1}],
        # stock[(sede, producto)] -> lista de {id_almacen, existencia}
        "stock": {},
        "precios": {1: 1000.0, 2: 2000.0},
        "pago": {"estado": "APROBADO", "referencia": "SIM-1", "marca": "VISA",
                 "ultimos4": "1111", "motivo": None},
        "descontado": [],      # (sede, lineas) aplicados
        "compensado": [],      # (sede, lineas) revertidos
        "reabastecido": [],    # (sede_destino, reabastos)
        "reabasto_revertido": [],
        "descontar_falla_en": None,  # id_sede que lanza 409 al descontar
    }

    monkeypatch.setattr(ventas, "_vendedores", lambda sede: [{"id_empleado": sede * 5 + 2}])
    monkeypatch.setattr(ventas, "_precios", lambda ids: estado["precios"])
    monkeypatch.setattr(ventas, "_cobertura", lambda ciudad: estado["cobertura"])
    monkeypatch.setattr(ventas, "_existencias",
                        lambda sede, prod: estado["stock"].get((sede, prod), []))
    monkeypatch.setattr(ventas, "_resolver_cliente",
                        lambda datos, ciudad, direccion: 77)

    def descontar(id_sede, lineas):
        from fastapi import HTTPException
        if estado["descontar_falla_en"] == id_sede:
            raise HTTPException(409, "sin stock")
        estado["descontado"].append((id_sede, lineas))

    def compensar(descontado):
        for id_sede, lineas in descontado.items():
            estado["compensado"].append((id_sede, lineas))

    def autorizar(clave, valor, tarjeta):
        return estado["pago"]

    def reabastecer(id_sede_destino, reabastos):
        estado["reabastecido"].append((id_sede_destino, reabastos))
        return 555  # id_transferencia simulado

    def revertir(id_sede_destino, reabastos, id_transf):
        estado["reabasto_revertido"].append((id_sede_destino, reabastos, id_transf))

    monkeypatch.setattr(ventas, "_descontar", descontar)
    monkeypatch.setattr(ventas, "_compensar", compensar)
    monkeypatch.setattr(ventas, "_autorizar_pago", autorizar)
    monkeypatch.setattr(ventas, "_reabastecer", reabastecer)
    monkeypatch.setattr(ventas, "_revertir_reabasto", revertir)

    conexion = ConexionFalsa()

    @contextmanager
    def conexion_ctx():
        yield conexion

    monkeypatch.setattr(ventas.db, "conexion", conexion_ctx)
    estado["conexion"] = conexion
    return estado


def cuerpo(items):
    return {
        "cliente": {"tipo_documento": "CC", "num_documento": "123",
                    "nombre_completo": "Ana Perez", "correo": "ana@ej.co"},
        "ciudad_entrega": "Bogota", "direccion_entrega": "Calle 1",
        "items": items,
        "tarjeta": {"numero": "4111111111111111", "nombre": "Ana",
                    "mes_exp": 12, "anio_exp": 2099, "cvv": "123"},
    }


def test_checkout_una_sede_confirmado(cliente, escenario):
    escenario["stock"] = {(1, 1): [{"id_almacen": 1, "existencia": 10}]}
    r = cliente.post("/api/ventas/checkout", json=cuerpo([{"id_producto": 1, "cantidad": 3}]))
    assert r.status_code == 200
    cuerpo_r = r.json()
    assert cuerpo_r["estado"] == "CONFIRMADO"
    assert cuerpo_r["total"] == 3000.0
    assert len(cuerpo_r["pedidos"]) == 1
    assert cuerpo_r["pedidos"][0]["id_sede"] == 1


def test_checkout_pedido_dividido_entre_dos_sedes(cliente, escenario):
    # La sede 1 (prioridad 1) solo tiene 2; la sede 2 (prioridad 2) cubre el resto.
    escenario["cobertura"] = [{"id_sede": 1, "prioridad": 1},
                              {"id_sede": 2, "prioridad": 2}]
    escenario["stock"] = {
        (1, 1): [{"id_almacen": 1, "existencia": 2}],
        (2, 1): [{"id_almacen": 2, "existencia": 10}],
    }
    r = cliente.post("/api/ventas/checkout", json=cuerpo([{"id_producto": 1, "cantidad": 5}]))
    assert r.status_code == 200
    pedidos = r.json()["pedidos"]
    assert {p["id_sede"] for p in pedidos} == {1, 2}
    por_sede = {p["id_sede"]: p["lineas"][0]["cantidad"] for p in pedidos}
    assert por_sede == {1: 2, 2: 3}


def test_checkout_sin_stock_ni_en_cd_responde_409_sin_descontar(cliente, escenario):
    # La sede tiene 1, el CD (sede 4) no tiene nada: no se puede cubrir.
    escenario["stock"] = {(1, 1): [{"id_almacen": 1, "existencia": 1}]}
    r = cliente.post("/api/ventas/checkout", json=cuerpo([{"id_producto": 1, "cantidad": 5}]))
    assert r.status_code == 409
    assert escenario["descontado"] == []       # no se descontó nada
    assert escenario["reabastecido"] == []      # no se reabasteció nada


def test_reabastecimiento_desde_cd_cuando_la_sede_no_alcanza(cliente, escenario):
    # La sede 1 tiene 2; el CD (sede 4) tiene 10. El faltante (3) viene del CD.
    escenario["stock"] = {
        (1, 1): [{"id_almacen": 1, "existencia": 2}],
        (4, 1): [{"id_almacen": 4, "existencia": 10}],
    }
    r = cliente.post("/api/ventas/checkout", json=cuerpo([{"id_producto": 1, "cantidad": 5}]))
    assert r.status_code == 200
    cuerpo_r = r.json()
    assert cuerpo_r["estado"] == "CONFIRMADO"
    assert cuerpo_r["reabastecimiento"] == 555
    # Se reabasteció el faltante (3) a la sede principal (1).
    assert escenario["reabastecido"] == [(1, [{"id_producto": 1, "cantidad": 3}])]
    # El pedido queda todo en la sede 1 (lo propio + lo reabastecido), en una
    # sola línea consolidada de 5 unidades.
    pedidos = cuerpo_r["pedidos"]
    assert len(pedidos) == 1 and pedidos[0]["id_sede"] == 1
    assert pedidos[0]["lineas"] == [{"id_producto": 1, "cantidad": 5}]


def test_reabasto_se_revierte_si_el_pago_se_rechaza(cliente, escenario):
    escenario["stock"] = {
        (1, 1): [{"id_almacen": 1, "existencia": 2}],
        (4, 1): [{"id_almacen": 4, "existencia": 10}],
    }
    escenario["pago"] = {"estado": "RECHAZADO", "referencia": "SIM-9",
                         "marca": "VISA", "ultimos4": "1111", "motivo": "rechazo"}
    r = cliente.post("/api/ventas/checkout", json=cuerpo([{"id_producto": 1, "cantidad": 5}]))
    assert r.status_code == 200
    assert r.json()["estado"] == "RECHAZADO"
    # Tanto el descuento como el reabastecimiento se revirtieron.
    assert escenario["compensado"]
    assert escenario["reabasto_revertido"] == [(1, [{"id_producto": 1, "cantidad": 3}], 555)]


def test_pago_rechazado_compensa_el_stock(cliente, escenario):
    escenario["stock"] = {(1, 1): [{"id_almacen": 1, "existencia": 10}]}
    escenario["pago"] = {"estado": "RECHAZADO", "referencia": "SIM-9",
                         "marca": "VISA", "ultimos4": "1111",
                         "motivo": "La entidad rechazó la transacción."}
    r = cliente.post("/api/ventas/checkout", json=cuerpo([{"id_producto": 1, "cantidad": 3}]))
    assert r.status_code == 200
    assert r.json()["estado"] == "RECHAZADO"
    # Lo descontado se revirtió.
    assert escenario["descontado"] and escenario["compensado"]


def test_fallo_al_descontar_segunda_sede_compensa_la_primera(cliente, escenario):
    escenario["cobertura"] = [{"id_sede": 1, "prioridad": 1},
                              {"id_sede": 2, "prioridad": 2}]
    escenario["stock"] = {
        (1, 1): [{"id_almacen": 1, "existencia": 2}],
        (2, 1): [{"id_almacen": 2, "existencia": 10}],
    }
    escenario["descontar_falla_en"] = 2  # la segunda sede falla al descontar
    r = cliente.post("/api/ventas/checkout", json=cuerpo([{"id_producto": 1, "cantidad": 5}]))
    assert r.status_code == 409
    # La sede 1 alcanzó a descontar y debe compensarse; no se registró pedido.
    assert (1, [{"id_almacen": 1, "id_producto": 1, "cantidad": 2}]) in escenario["descontado"]
    assert escenario["compensado"]


def test_checkout_rechaza_carrito_vacio(cliente, escenario):
    r = cliente.post("/api/ventas/checkout", json=cuerpo([]))
    assert r.status_code == 422

@pytest.mark.parametrize("modalidad,abono,esperado", [
    ("PENDIENTE", None, 0),
    ("PARCIAL", "1000.25", 1000.25),
])
def test_registra_venta_con_saldo(cliente, escenario, modalidad, abono, esperado):
    escenario["stock"] = {(1, 1): [{"id_almacen": 1, "existencia": 5}]}
    datos = cuerpo([{"id_producto": 1, "cantidad": 3}])
    datos.update(id_sede=1, id_empleado=7, modalidad=modalidad, abono=abono)
    if modalidad == "PENDIENTE":
        datos.pop("tarjeta")
    respuesta = cliente.post("/api/ventas/checkout", json=datos)
    assert respuesta.status_code == 200
    resultado = respuesta.json()
    assert resultado["estado"] == "PENDIENTE"
    assert resultado["saldo"] == 3000 - esperado
    assert resultado["pedidos"][0]["id_empleado"] == 7
    inserciones = escenario["conexion"].inserts
    encabezado = next(params for sql, params in inserciones if "INSERT INTO ventas.pedidos_venta" in sql)
    pago = next(params for sql, params in inserciones if "INSERT INTO ventas.pagos" in sql)
    assert encabezado["estado"] == "PENDIENTE"
    assert pago[-1] == ("PENDIENTE" if modalidad == "PENDIENTE" else "CONFIRMADO")


def test_rechaza_vendedor_ajeno_a_la_sede(cliente, escenario):
    escenario["stock"] = {(1, 1): [{"id_almacen": 1, "existencia": 5}]}
    datos = cuerpo([{"id_producto": 1, "cantidad": 3}])
    datos.update(id_sede=1, id_empleado=12)
    assert cliente.post("/api/ventas/checkout", json=datos).status_code == 422
    assert not escenario["descontado"]
