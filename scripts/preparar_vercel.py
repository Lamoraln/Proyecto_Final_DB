"""Prepara cada servicio para desplegarlo como proyecto independiente en Vercel.

Vercel solo ve la carpeta del proyecto, así que cada servicio recibe:
- una copia de comun.py y gestion.py en los servicios con gestión;
- una copia de pago.py en Ventas, porque el pago corre en proceso;
- index.py, que expone la aplicación FastAPI como `app`;
- requirements.txt completo (sin referencias a rutas padre);
- .vercelignore para no subir .env, claves ni cachés.

Ejecutar desde la raíz del proyecto cada vez que cambien comun.py, gestion.py o pago.py:
    python scripts/preparar_vercel.py
"""
from pathlib import Path
import shutil

RAIZ = Path(__file__).resolve().parents[1]
SERVICIOS = RAIZ / "services"

# carpeta del servicio -> módulo de la aplicación
PROYECTOS = {
    "catalogo-service": "catalogo",
    "inventario-service": "inventario",
    "identidad-service": "identidad",
    "compras-service": "compras",
    "ventas-service": "ventas",
    "reportes-service": "reportes",
}

IGNORAR = """.env
.env.*
.claves/
.venv/
__pycache__/
*.log
tests/
"""


def preparar(carpeta: str, modulo: str, requisitos: str) -> None:
    destino = SERVICIOS / carpeta
    shutil.copyfile(SERVICIOS / "comun.py", destino / "comun.py")
    if modulo != "reportes":
        shutil.copyfile(SERVICIOS / "gestion.py", destino / "gestion.py")
    if modulo == "ventas":
        shutil.copyfile(SERVICIOS / "pago-simulado" / "pago.py", destino / "pago.py")
    (destino / "index.py").write_text(
        f'"""Punto de entrada para Vercel (generado por scripts/preparar_vercel.py)."""\n'
        f"from {modulo} import app  # noqa: F401\n",
        encoding="utf-8",
    )
    (destino / "requirements.txt").write_text(requisitos, encoding="utf-8")
    (destino / ".vercelignore").write_text(IGNORAR, encoding="utf-8")
    print(f"preparado: {carpeta}")


def main() -> None:
    requisitos = (RAIZ / "requirements.txt").read_text(encoding="utf-8")
    for carpeta, modulo in PROYECTOS.items():
        preparar(carpeta, modulo, requisitos)


if __name__ == "__main__":
    main()
