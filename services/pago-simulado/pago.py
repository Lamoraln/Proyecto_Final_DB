"""Pasarela de pago simulada para la tienda DistribuRed.

Imita una pasarela real: valida la tarjeta por formato (Luhn, vencimiento y
CVV) y decide el resultado al azar con una probabilidad de aprobación
configurable. No procesa dinero ni almacena el número completo: solo guarda la
marca y los últimos cuatro dígitos. La idempotencia por clave evita cobrar dos
veces el mismo intento si el cliente reintenta.

No usa PostgreSQL: las autorizaciones viven en memoria del proceso, suficiente
para la demostración y para el reintento idempotente dentro de una sesión.
"""
import os
import random
import re
from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

app = FastAPI(title="DistribuRed · Pago simulado")

# Probabilidad de aprobación configurable (por defecto 85%).
PROB_APROBACION = float(os.getenv("PAGO_PROB_APROBACION", "0.85"))
# Semilla opcional para pruebas deterministas.
_semilla = os.getenv("PAGO_SEMILLA")
_rng = random.Random(int(_semilla)) if _semilla is not None else random.Random()

# Almacén en memoria: clave_idempotencia -> autorización ya resuelta.
_autorizaciones: dict[str, dict] = {}


def luhn_valido(numero: str) -> bool:
    # Algoritmo de Luhn: valida el dígito de control de la tarjeta.
    digitos = [int(d) for d in numero]
    suma = 0
    for i, d in enumerate(reversed(digitos)):
        if i % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        suma += d
    return suma % 10 == 0


def marca_tarjeta(numero: str) -> str:
    # Marca aproximada por el primer dígito/rango, al estilo de una pasarela.
    if numero.startswith("4"):
        return "VISA"
    if numero[:2] in {"51", "52", "53", "54", "55"} or 2221 <= int(numero[:4]) <= 2720:
        return "MASTERCARD"
    if numero[:2] in {"34", "37"}:
        return "AMEX"
    return "OTRA"


class Tarjeta(BaseModel):
    numero: str = Field(min_length=13, max_length=19)
    nombre: str = Field(min_length=1, max_length=100)
    mes_exp: int = Field(ge=1, le=12)
    anio_exp: int = Field(ge=2020, le=2100)
    cvv: str = Field(min_length=3, max_length=4)


class SolicitudPago(BaseModel):
    clave_idempotencia: str = Field(min_length=8, max_length=100)
    valor: float = Field(gt=0)
    moneda: str = Field(default="COP", min_length=3, max_length=3)
    tarjeta: Tarjeta


def _validar_formato(tarjeta: Tarjeta):
    numero = re.sub(r"[ -]", "", tarjeta.numero)
    if not numero.isdigit():
        raise HTTPException(422, "El número de tarjeta solo admite dígitos.")
    if not luhn_valido(numero):
        raise HTTPException(422, "El número de tarjeta no es válido.")
    if not tarjeta.cvv.isdigit():
        raise HTTPException(422, "El CVV solo admite dígitos.")
    # Vencimiento: fin del mes indicado debe ser futuro.
    ahora = datetime.now(timezone.utc)
    if (tarjeta.anio_exp, tarjeta.mes_exp) < (ahora.year, ahora.month):
        raise HTTPException(422, "La tarjeta está vencida.")
    return numero


@app.get("/salud")
def salud():
    return {"servicio": "Pago simulado", "prob_aprobacion": PROB_APROBACION}


@app.post("/api/pago/autorizar")
def autorizar(solicitud: SolicitudPago):
    # Reintento idempotente: misma clave devuelve la misma resolución.
    previa = _autorizaciones.get(solicitud.clave_idempotencia)
    if previa is not None:
        return previa

    numero = _validar_formato(solicitud.tarjeta)
    aprobado = _rng.random() < PROB_APROBACION
    resultado = {
        "clave_idempotencia": solicitud.clave_idempotencia,
        "estado": "APROBADO" if aprobado else "RECHAZADO",
        "referencia": f"SIM-{_rng.randint(10**9, 10**10 - 1)}",
        "marca": marca_tarjeta(numero),
        "ultimos4": numero[-4:],
        "valor": solicitud.valor,
        "moneda": solicitud.moneda,
        "fecha": datetime.now(timezone.utc).isoformat(),
        "motivo": None if aprobado else "La entidad rechazó la transacción.",
    }
    _autorizaciones[solicitud.clave_idempotencia] = resultado
    return resultado


@app.get("/api/pago/consultar/{clave_idempotencia}")
def consultar(clave_idempotencia: str):
    resultado = _autorizaciones.get(clave_idempotencia)
    if resultado is None:
        raise HTTPException(404, "No existe una autorización con esa clave.")
    return resultado
