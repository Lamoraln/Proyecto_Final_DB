"""Pruebas de disponibilidad de la clave pública JWT."""

import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials

from comun import sesion


def test_clave_publica_inexistente_responde_503(monkeypatch, tmp_path):
    """Comprueba que el servicio responda 503 si no encuentra la clave pública."""

    archivo_inexistente = tmp_path / "clave_publica_inexistente.pem"

    monkeypatch.delenv("JWT_PUBLIC_KEY", raising=False)
    monkeypatch.setenv("JWT_PUBLIC_KEY_FILE", str(archivo_inexistente))

    credenciales = HTTPAuthorizationCredentials(
        scheme="Bearer",
        credentials="token-de-prueba",
    )

    with pytest.raises(HTTPException) as error:
        sesion(credenciales)

    assert error.value.status_code == 503
    assert "clave pública" in error.value.detail.lower()
