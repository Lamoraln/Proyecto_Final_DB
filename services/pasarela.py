import os
import re

import httpx
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(title="DistribuRed")
# La pasarela es solo API: reparte las llamadas /api/... a cada servicio.
# La web (tienda y panel) la sirve el proyecto Astro en 'tienda/'.
PUERTOS = {"catalogo": 8001, "inventarios": 8002, "identidad": 8003,
           "compras": 8004, "ventas": 8005, "reportes": 8006, "pago": 8007}

# La web llama a la pasarela desde otro origen (Astro). Permitimos el origen
# configurado: en desarrollo el dev server de Astro; en producción, Vercel.
_origenes = [o.strip() for o in os.getenv(
    "ORIGENES_WEB", "http://localhost:4321,http://127.0.0.1:4321").split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_origenes,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["authorization", "content-type"],
)


@app.api_route("/api/{servicio}", methods=["GET"])
@app.api_route("/api/{servicio}/{recurso:path}", methods=["GET", "POST", "PATCH", "DELETE"])
async def api(servicio: str, request: Request, recurso: str = ""):
    puerto = PUERTOS.get(servicio)
    if puerto is None or not re.fullmatch(r"[a-zA-Z0-9_/-]*", recurso):
        raise HTTPException(404, "Servicio desconocido.")
    # Los endpoints servicio-a-servicio (/interno/...) no se exponen al público.
    if recurso.split("/", 1)[0] == "interno":
        raise HTTPException(404, "Servicio desconocido.")
    ruta = f"/api/{servicio}" + (f"/{recurso}" if recurso else "")
    if recurso == "estado-servicio":
        if request.method != "GET":
            raise HTTPException(405, "Método no permitido.")
        ruta = "/salud"
    # Pasamos el token y el tipo de contenido al servicio que recibe la solicitud.
    headers = {k: request.headers[k] for k in ("authorization", "content-type") if k in request.headers}
    try:
        async with httpx.AsyncClient(timeout=15, trust_env=False) as cliente:
            respuesta = await cliente.request(
                request.method, f"http://127.0.0.1:{puerto}{ruta}",
                params=request.query_params, content=await request.body(), headers=headers,
            )
    # Si una API está apagada, solo falla la llamada a esa API.
    except httpx.RequestError as error:
        raise HTTPException(503, f"El servicio {servicio} no está disponible.") from error
    return Response(
        respuesta.content, status_code=respuesta.status_code,
        headers={k: respuesta.headers[k] for k in ("content-type", "www-authenticate")
                 if k in respuesta.headers} | {"Cache-Control": "no-store"},
    )
