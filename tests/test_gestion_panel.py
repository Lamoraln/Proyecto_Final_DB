from contextlib import contextmanager

from fastapi import FastAPI
from fastapi.testclient import TestClient

from gestion import montar_gestion


class BasePrueba:
    config = {}

    def __init__(self, filas):
        self.filas = iter(filas)
        self.operaciones = []

    @contextmanager
    def conexion(self):
        yield self

    def execute(self, consulta, parametros):
        texto = consulta.as_string() if hasattr(consulta, "as_string") else consulta
        self.operaciones.append((texto, parametros))
        return self

    def fetchone(self):
        return next(self.filas)


def servicio(esquema, filas):
    base = BasePrueba(filas)
    app = FastAPI()
    montar_gestion(app, base, esquema)
    return TestClient(app), base


def cabecera(emitir, rol, sede=1):
    return {"Authorization": f"Bearer {emitir(rol=rol, sede=sede)}"}


def test_responsable_edita_inventario_de_su_sede(emitir_token, monkeypatch):
    monkeypatch.setattr("gestion.almacenes_autorizados", lambda *_: [10])
    fila = {"id_sede": 1, "id_almacen": 10, "id_producto": 20, "stock_minimo": 8}
    cliente, db = servicio("inventarios", [fila, fila])
    respuesta = cliente.patch("/api/inventarios/gestion/inventarios/1-10-20",
                              json={"stock_minimo": 8},
                              headers=cabecera(emitir_token, "RESP_INVENTARIO"))
    assert respuesta.status_code == 200
    assert 'UPDATE "inventarios"."inventarios"' in db.operaciones[-1][0]
    assert db.operaciones[-1][1][-3:] == (1, 10, 20)


def test_administrador_elimina_asociacion(emitir_token):
    fila = {"id_producto": 1, "id_proveedor": 2}
    cliente, db = servicio("catalogo", [fila, fila])
    respuesta = cliente.delete("/api/catalogo/gestion/producto_proveedor/1-2",
                               headers=cabecera(emitir_token, "ADMINISTRADOR"))
    assert respuesta.status_code == 200
    assert 'DELETE FROM "catalogo"."producto_proveedor"' in db.operaciones[-1][0]


def test_gerencia_no_escribe(emitir_token):
    cliente, db = servicio("catalogo", [])
    respuesta = cliente.patch("/api/catalogo/gestion/productos/1", json={"nombre": "Otro"},
                              headers=cabecera(emitir_token, "GERENCIA"))
    assert respuesta.status_code == 403
    assert not db.operaciones


def test_vendedor_no_edita_otra_sede(emitir_token):
    cliente, db = servicio("ventas", [{"id_sede": 2, "id_pedido": 10}])
    respuesta = cliente.patch("/api/ventas/gestion/pedidos_venta/2-10", json={"estado": "CANCELADO"},
                              headers=cabecera(emitir_token, "VENDEDOR"))
    assert respuesta.status_code == 403
    assert not db.operaciones


def test_compras_no_elimina(emitir_token):
    cliente, db = servicio("compras", [])
    respuesta = cliente.delete("/api/compras/gestion/ordenes_compra/20",
                               headers=cabecera(emitir_token, "RESP_COMPRAS"))
    assert respuesta.status_code == 403
    assert not db.operaciones


def test_vendedor_no_edita_pedido_tienda(emitir_token, monkeypatch):
    monkeypatch.setattr("gestion.almacenes_autorizados", lambda *_: [10])
    cliente, db = servicio("ventas", [
        {"id_sede": 1, "id_pedido": 20, "id_almacen": 10},
        {"canal": "TIENDA", "estado": "CONFIRMADO"},
    ])
    respuesta = cliente.patch("/api/ventas/gestion/pedidos_venta/1-20", json={"estado": "CANCELADO"},
                              headers=cabecera(emitir_token, "VENDEDOR"))
    assert respuesta.status_code == 409
    assert len(db.operaciones) == 2
