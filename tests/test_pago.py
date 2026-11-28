"""Pruebas del servicio de pago simulado.

La semilla y la probabilidad se fijan por variables de entorno antes de
recargar el módulo, de modo que el resultado aleatorio sea determinista.
"""
import importlib
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "services" / "pago-simulado"))

# Tarjeta de prueba válida por Luhn (número de ejemplo estándar de VISA).
TARJETA_OK = {"numero": "4111111111111111", "nombre": "Ana Perez",
              "mes_exp": 12, "anio_exp": 2099, "cvv": "123"}


def cargar(monkeypatch, prob="1.0", semilla="7"):
    monkeypatch.setenv("PAGO_PROB_APROBACION", prob)
    monkeypatch.setenv("PAGO_SEMILLA", semilla)
    import pago
    return importlib.reload(pago)


def solicitud(**cambios):
    base = {"clave_idempotencia": "pedido-0001-abc", "valor": 150000.0,
            "moneda": "COP", "tarjeta": dict(TARJETA_OK)}
    base.update(cambios)
    return base


def test_aprobado_con_probabilidad_total(monkeypatch):
    pago = cargar(monkeypatch, prob="1.0")
    cliente = TestClient(pago.app)
    r = cliente.post("/api/pago/autorizar", json=solicitud())
    assert r.status_code == 200
    cuerpo = r.json()
    assert cuerpo["estado"] == "APROBADO"
    assert cuerpo["ultimos4"] == "1111"
    assert cuerpo["marca"] == "VISA"
    # Nunca se devuelve el número completo.
    assert "numero" not in cuerpo


def test_rechazado_con_probabilidad_cero(monkeypatch):
    pago = cargar(monkeypatch, prob="0.0")
    cliente = TestClient(pago.app)
    cuerpo = cliente.post("/api/pago/autorizar", json=solicitud()).json()
    assert cuerpo["estado"] == "RECHAZADO"
    assert cuerpo["motivo"] is not None


def test_idempotencia_misma_clave_misma_respuesta(monkeypatch):
    pago = cargar(monkeypatch, prob="0.5", semilla="42")
    cliente = TestClient(pago.app)
    primera = cliente.post("/api/pago/autorizar", json=solicitud()).json()
    # Segundo intento con la misma clave: idéntica resolución, sin re-sortear.
    segunda = cliente.post("/api/pago/autorizar", json=solicitud(valor=999.0)).json()
    assert primera == segunda


def test_numero_invalido_por_luhn_responde_422(monkeypatch):
    pago = cargar(monkeypatch)
    cliente = TestClient(pago.app)
    mala = dict(TARJETA_OK, numero="4111111111111112")  # falla Luhn
    r = cliente.post("/api/pago/autorizar",
                     json=solicitud(clave_idempotencia="otra-clave-1", tarjeta=mala))
    assert r.status_code == 422


def test_tarjeta_vencida_responde_422(monkeypatch):
    pago = cargar(monkeypatch)
    cliente = TestClient(pago.app)
    vencida = dict(TARJETA_OK, mes_exp=1, anio_exp=2021)
    r = cliente.post("/api/pago/autorizar",
                     json=solicitud(clave_idempotencia="otra-clave-2", tarjeta=vencida))
    assert r.status_code == 422


def test_cvv_no_numerico_responde_422(monkeypatch):
    pago = cargar(monkeypatch)
    cliente = TestClient(pago.app)
    mal_cvv = dict(TARJETA_OK, cvv="abc")
    r = cliente.post("/api/pago/autorizar",
                     json=solicitud(clave_idempotencia="otra-clave-3", tarjeta=mal_cvv))
    assert r.status_code == 422


def test_consultar_autorizacion_existente_y_ausente(monkeypatch):
    pago = cargar(monkeypatch, prob="1.0")
    cliente = TestClient(pago.app)
    cliente.post("/api/pago/autorizar", json=solicitud(clave_idempotencia="consulta-1"))
    assert cliente.get("/api/pago/consultar/consulta-1").status_code == 200
    assert cliente.get("/api/pago/consultar/no-existe").status_code == 404


def test_luhn_y_marca(monkeypatch):
    pago = cargar(monkeypatch)
    assert pago.luhn_valido("4111111111111111")
    assert not pago.luhn_valido("1234567890123456")
    assert pago.marca_tarjeta("4111111111111111") == "VISA"
    assert pago.marca_tarjeta("5500000000000004") == "MASTERCARD"
    assert pago.marca_tarjeta("340000000000009") == "AMEX"
