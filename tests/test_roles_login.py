"""Pruebas adicionales de inicio de sesión para los roles de DistribuRed."""

import pytest
from argon2 import PasswordHasher
from fastapi.testclient import TestClient

import identidad


HASH = PasswordHasher().hash("clave-prueba-roles-2026")

ROLES_GLOBALES = ("ADMINISTRADOR", "GERENCIA", "AUDITOR")


@pytest.fixture
def cliente():
    return TestClient(identidad.app)


@pytest.fixture
def base_usuarios(monkeypatch):
    """Simula la consulta de usuarios sin conectarse a PostgreSQL."""
    filas = {
        "id_usuario": 25,
        "id_empleado": 12,
        "password_hash": HASH,
        "rol": "VENDEDOR",
        "estado": "ACTIVO",
        "id_sede": 2,
        "nombre_completo": "Usuario de Prueba",
        "estado_empleado": "ACTIVO",
    }

    def consultar(consulta, parametros=None):
        if "identidad.usuarios u" in consulta and "JOIN" in consulta:
            return [filas]
        return []

    monkeypatch.setattr(identidad.db, "consultar", consultar)
    return filas


@pytest.mark.parametrize(
    ("rol", "sedes_esperadas"),
    [
        ("ADMINISTRADOR", None),
        ("GERENCIA", None),
        ("AUDITOR", None),
        ("RESP_INVENTARIO", [2]),
        ("RESP_COMPRAS", [2]),
        ("VENDEDOR", [2]),
    ],
)
def test_todos_los_roles_permitidos_pueden_iniciar_sesion(
    cliente, base_usuarios, claves, rol, sedes_esperadas
):
    """Comprueba los seis roles y el alcance de sedes de cada uno."""
    base_usuarios["rol"] = rol

    respuesta = cliente.post(
        "/api/identidad/login",
        json={
            "usuario": "usuario_prueba",
            "contrasena": "clave-prueba-roles-2026",
        },
    )

    assert respuesta.status_code == 200

    perfil = respuesta.json()["perfil"]

    assert perfil["rol"] == rol
    assert perfil["sedes"] == sedes_esperadas
    assert (rol in ROLES_GLOBALES) == (sedes_esperadas is None)


@pytest.mark.parametrize(
    ("estado_usuario", "estado_empleado"),
    [
        ("ACTIVO", "ACTIVO"),
        ("ACTIVA", "ACTIVO"),
        ("ACTIVO", "ACTIVA"),
        ("ACTIVA", "ACTIVA"),
    ],
)
def test_login_acepta_todas_las_combinaciones_de_estados_activos(
    cliente, base_usuarios, claves, estado_usuario, estado_empleado
):
    """Comprueba que usuario y empleado puedan usar cualquiera de los estados activos."""
    base_usuarios["estado"] = estado_usuario
    base_usuarios["estado_empleado"] = estado_empleado

    respuesta = cliente.post(
        "/api/identidad/login",
        json={
            "usuario": "usuario_prueba",
            "contrasena": "clave-prueba-roles-2026",
        },
    )

    assert respuesta.status_code == 200
    assert respuesta.json()["perfil"]["rol"] == "VENDEDOR"
