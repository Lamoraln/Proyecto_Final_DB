"""Pruebas de la pasarela para la tienda.

Verifican que la pasarela bloquea los endpoints servicio-a-servicio (/interno/)
y que enruta el checkout público al servicio de Ventas. Las llamadas aguas
abajo se simulan con un transporte httpx falso, sin levantar los servicios.
"""
import httpx
import pytest
from fastapi.testclient import TestClient

import pasarela


@pytest.fixture
def cliente(monkeypatch):
    # Sustituye el AsyncClient de la pasarela por uno con transporte simulado:
    # responde 200 y refleja la ruta a la que se habría llamado.
    async def handler(request):
        return httpx.Response(200, json={"ruta": request.url.path,
                                         "metodo": request.method})

    transporte = httpx.MockTransport(handler)
    original = httpx.AsyncClient

    def fabrica(*args, **kwargs):
        kwargs.pop("trust_env", None)
        return original(transport=transporte, **kwargs)

    monkeypatch.setattr(pasarela.httpx, "AsyncClient", fabrica)
    # Evita montar los estáticos ausentes durante el test.
    return TestClient(pasarela.app)


@pytest.mark.parametrize("ruta", [
    "/api/inventarios/interno/existencias",
    "/api/inventarios/interno/descontar",
    "/api/catalogo/interno/cliente",
])
def test_interno_bloqueado_por_la_pasarela(cliente, ruta):
    # GET para existencias, POST para los demás: ambos deben dar 404.
    r = cliente.get(ruta) if ruta.endswith("existencias") else cliente.post(ruta, json={})
    assert r.status_code == 404


def test_checkout_se_enruta_a_ventas(cliente):
    r = cliente.post("/api/ventas/checkout", json={"x": 1})
    assert r.status_code == 200
    assert r.json()["ruta"] == "/api/ventas/checkout"


def test_catalogo_publico_se_enruta(cliente):
    r = cliente.get("/api/catalogo/tienda/productos")
    assert r.status_code == 200
    assert r.json()["ruta"] == "/api/catalogo/tienda/productos"


def test_servicio_desconocido_responde_404(cliente):
    assert cliente.get("/api/inexistente/cosa").status_code == 404
