import logging
import os
from decimal import Decimal
import uuid
from contextlib import nullcontext
from datetime import datetime, timezone
from typing import Literal

import httpx
from fastapi import Depends, HTTPException, Query
from fastapi.encoders import jsonable_encoder
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field, model_validator

from comun import BaseDatos, GLOBAL, permitir, servicio

# El pago simulado vive en el mismo proyecto de Vercel: se importa en proceso.
# En local, si no hay copia junto al servicio, se usa la carpeta pago-simulado.
try:
    import pago as pasarela_pago
except ImportError:
    import sys
    from pathlib import Path as _Path
    sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "pago-simulado"))
    import pago as pasarela_pago
from gestion import montar_gestion

db = BaseDatos(__file__, "db_ventas")
app = servicio("Ventas y Pagos", db)
montar_gestion(app, db, "ventas")
lectura = permitir(*GLOBAL, "VENDEDOR")


# =========================================================================
# CHECKOUT DE LA TIENDA (público)
# Orquesta la compra de un cliente invitado sin transacción distribuida:
# usa Catálogo para la cobertura, Identidad para validar el vendedor e
# Inventarios para reservar existencias. Registra el pedido y el pago en Ventas.
# Si el cobro es rechazado o falla la escritura, intenta compensar el stock.
# =========================================================================

logger = logging.getLogger(__name__)
CFG = db.config
URL_CATALOGO = (CFG.get("URL_CATALOGO") or "http://127.0.0.1:8001").rstrip("/")
URL_INVENTARIO = (CFG.get("URL_INVENTARIO") or "http://127.0.0.1:8002").rstrip("/")
URL_IDENTIDAD = (CFG.get("URL_IDENTIDAD") or "http://127.0.0.1:8003").rstrip("/")
SECRETO = CFG.get("SECRETO_INTERNO") or os.getenv("SECRETO_INTERNO")
# Centro de Distribución: no vende al cliente, reabastece a las sedes de venta.
CD_SEDE = int(CFG.get("CD_SEDE") or 4)
CD_ALMACEN = int(CFG.get("CD_ALMACEN") or 4)
# Almacén principal de cada sede de venta (coincide con su id de sede).
ALMACEN_POR_SEDE = {1: 1, 2: 2, 3: 3}


def _interno():
    return {"X-Servicio-Interno": SECRETO or ""}


class LineaCompra(BaseModel):
    id_producto: int = Field(gt=0)
    cantidad: int = Field(gt=0, le=10000)


class DatosCliente(BaseModel):
    tipo_documento: str = Field(min_length=1, max_length=20)
    num_documento: str = Field(min_length=1, max_length=30)
    nombre_completo: str = Field(min_length=1, max_length=150)
    correo: str = Field(min_length=3, max_length=100)
    telefono: str | None = Field(default=None, max_length=30)


class Tarjeta(BaseModel):
    numero: str = Field(min_length=13, max_length=19)
    nombre: str = Field(min_length=1, max_length=100)
    mes_exp: int = Field(ge=1, le=12)
    anio_exp: int = Field(ge=2020, le=2100)
    cvv: str = Field(min_length=3, max_length=4)


class Checkout(BaseModel):
    cliente: DatosCliente
    solicitud: uuid.UUID | None = None
    ciudad_entrega: str = Field(min_length=1, max_length=50)
    direccion_entrega: str = Field(min_length=1, max_length=150)
    items: list[LineaCompra] = Field(min_length=1)
    tarjeta: Tarjeta | None = None
    id_sede: int | None = Field(default=None, gt=0)
    id_empleado: int | None = Field(default=None, gt=0)
    modalidad: Literal["TOTAL", "PARCIAL", "PENDIENTE"] = "TOTAL"
    abono: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=2)

    @model_validator(mode="after")
    def validar_modalidad(self):
        if self.id_empleado is not None and self.id_sede is None:
            raise ValueError("Selecciona la sede antes de elegir el vendedor.")
        if self.modalidad != "PENDIENTE" and self.tarjeta is None:
            raise ValueError("El pago simulado requiere una tarjeta de prueba.")
        if (self.modalidad == "PARCIAL") != (self.abono is not None):
            raise ValueError("Indica el abono únicamente para un pago parcial.")
        if len({item.id_producto for item in self.items}) != len(self.items):
            raise ValueError("Agrupa las cantidades del mismo producto en una sola línea.")
        return self


def _cobertura(ciudad: str) -> list[dict]:
    r = httpx.get(f"{URL_CATALOGO}/api/catalogo/tienda/cobertura",
                  params={"ciudad": ciudad}, timeout=10, trust_env=False)
    if r.status_code == 404:
        raise HTTPException(400, "No hay cobertura para la ciudad indicada.")
    r.raise_for_status()
    return r.json()


def _sedes_venta(ciudad):
    sedes = [s for s in _cobertura(ciudad)
             if s["id_sede"] != CD_SEDE and s.get("tipo_sede", "VENTA") == "VENTA"]
    if not sedes:
        raise HTTPException(400, "Ninguna sede de venta cubre la ciudad.")
    return sedes


def _vendedores(id_sede):
    respuesta = httpx.get(f"{URL_IDENTIDAD}/api/identidad/interno/vendedores",
                          params={"id_sede": id_sede}, headers=_interno(),
                          timeout=5, trust_env=False)
    respuesta.raise_for_status()
    return respuesta.json()


@app.get("/api/ventas/checkout/opciones")
def opciones_checkout(ciudad: str = Query(min_length=1, max_length=50),
                      id_sede: int | None = Query(default=None, gt=0)):
    try:
        sedes = _sedes_venta(ciudad)
        if id_sede is None:
            return {"sedes": sedes}
        if not any(s["id_sede"] == id_sede for s in sedes):
            raise HTTPException(422, "La sede no atiende la ciudad de entrega.")
        return {"vendedores": _vendedores(id_sede)}
    except httpx.HTTPError as error:
        raise HTTPException(503, "No se pudieron consultar las opciones de compra.") from error


def _existencias(id_sede: int, id_producto: int) -> list[dict]:
    r = httpx.get(f"{URL_INVENTARIO}/api/inventarios/interno/existencias",
                  params={"id_sede": id_sede, "id_producto": id_producto},
                  headers=_interno(), timeout=10, trust_env=False)
    r.raise_for_status()
    return r.json()


def _asignar_sedes(items, cobertura):
    """Reparte cada línea entre las sedes de venta por orden de prioridad y,
    para lo que no alcance, planifica un reabastecimiento desde el CD a la sede
    de venta principal.

    Devuelve (plan, reabastos):
      plan: id_sede -> {id_almacen, lineas:[{id_almacen,id_producto,cantidad}]}
      reabastos: lista de {id_producto, cantidad} a traer del CD a la principal.
    Lanza 409 si ni las sedes de venta ni el CD cubren una línea.
    """
    pendientes = {it.id_producto: it.cantidad for it in items}
    plan: dict[int, dict] = {}

    # 1) Repartir con el stock existente en las sedes de venta (cobertura).
    for sede in cobertura:
        id_sede = sede["id_sede"]
        almacen_sede = ALMACEN_POR_SEDE.get(id_sede, id_sede)
        for id_producto, faltan in list(pendientes.items()):
            if faltan <= 0:
                continue
            for existencia in _existencias(id_sede, id_producto):
                if faltan <= 0:
                    break
                toma = min(faltan, existencia["existencia"])
                if toma <= 0:
                    continue
                destino = plan.setdefault(id_sede, {"id_almacen": almacen_sede, "lineas": []})
                destino["lineas"].append({"id_almacen": existencia["id_almacen"],
                                          "id_producto": id_producto, "cantidad": toma})
                pendientes[id_producto] = faltan - toma
                faltan -= toma

    # 2) Lo que falte se trae del CD a la sede de venta principal (prioridad 1).
    reabastos: list[dict] = []
    faltante = {p: v for p, v in pendientes.items() if v > 0}
    if faltante:
        principal = cobertura[0]["id_sede"]
        almacen_principal = ALMACEN_POR_SEDE.get(principal, principal)
        # Verificar que el CD tenga existencias suficientes para cada faltante.
        for id_producto, cantidad in faltante.items():
            disponible_cd = sum(e["existencia"] for e in _existencias(CD_SEDE, id_producto))
            if disponible_cd < cantidad:
                raise HTTPException(
                    409, f"Sin stock suficiente para el producto {id_producto}.")
            reabastos.append({"id_producto": id_producto, "cantidad": cantidad})
            # El faltante quedará en la sede principal tras el reabastecimiento.
            destino = plan.setdefault(principal, {"id_almacen": almacen_principal, "lineas": []})
            destino["lineas"].append({"id_almacen": almacen_principal,
                                      "id_producto": id_producto, "cantidad": cantidad})
    return plan, reabastos


def _reabastecer(id_sede_destino, reabastos) -> int:
    # Trae stock del CD a la sede de venta y registra la transferencia RECIBIDA.
    r = httpx.post(f"{URL_INVENTARIO}/api/inventarios/interno/reabastecer",
                   json={"id_sede_cd": CD_SEDE, "id_almacen_cd": CD_ALMACEN,
                         "id_sede_destino": id_sede_destino,
                         "id_almacen_destino": ALMACEN_POR_SEDE.get(id_sede_destino, id_sede_destino),
                         "lineas": reabastos},
                   headers=_interno(), timeout=10, trust_env=False)
    if r.status_code == 409:
        raise HTTPException(409, "El centro de distribución no cubre el pedido.")
    r.raise_for_status()
    return r.json()["id_transferencia"]


def _revertir_reabasto(id_sede_destino, reabastos, id_transferencia):
    try:
        respuesta = httpx.post(f"{URL_INVENTARIO}/api/inventarios/interno/revertir-reabasto",
                   params={"id_transferencia": id_transferencia},
                   json={"id_sede_cd": CD_SEDE, "id_almacen_cd": CD_ALMACEN,
                         "id_sede_destino": id_sede_destino,
                         "id_almacen_destino": ALMACEN_POR_SEDE.get(id_sede_destino, id_sede_destino),
                         "lineas": reabastos},
                   headers=_interno(), timeout=10, trust_env=False)
        respuesta.raise_for_status()
    except httpx.HTTPError:
        logger.error("No se pudo revertir el reabastecimiento %s", id_transferencia)


def _descontar(id_sede, lineas):
    r = httpx.post(f"{URL_INVENTARIO}/api/inventarios/interno/descontar",
                   json={"id_sede": id_sede, "lineas": lineas},
                   headers=_interno(), timeout=10, trust_env=False)
    if r.status_code == 409:
        raise HTTPException(409, "El stock cambió durante la compra.")
    r.raise_for_status()


def _compensar(descontado):
    # Devuelve a Inventarios todo lo ya descontado (mejor esfuerzo).
    for id_sede, lineas in descontado.items():
        try:
            respuesta = httpx.post(f"{URL_INVENTARIO}/api/inventarios/interno/compensar",
                       json={"id_sede": id_sede, "lineas": lineas},
                       headers=_interno(), timeout=10, trust_env=False)
            respuesta.raise_for_status()
        except httpx.HTTPError:
            logger.error("No se pudo compensar inventario de la sede %s", id_sede)


def _resolver_cliente(datos: DatosCliente, ciudad, direccion) -> int:
    r = httpx.post(f"{URL_CATALOGO}/api/catalogo/interno/cliente",
                   json={**datos.model_dump(), "ciudad": ciudad, "direccion": direccion},
                   headers=_interno(), timeout=10, trust_env=False)
    r.raise_for_status()
    return r.json()["id_cliente"]


def _autorizar_pago(clave, valor, tarjeta: Tarjeta) -> dict:
    # Llamada en proceso al pago simulado (sin HTTP).
    solicitud = pasarela_pago.SolicitudPago(
        clave_idempotencia=clave, valor=valor, moneda="COP",
        tarjeta=pasarela_pago.Tarjeta(**tarjeta.model_dump()),
    )
    return pasarela_pago.autorizar(solicitud)


def _precios(ids: list[int]) -> dict[int, Decimal]:
    # Precio de lista por producto, desde el catálogo público.
    r = httpx.get(f"{URL_CATALOGO}/api/catalogo/tienda/productos", timeout=10, trust_env=False)
    r.raise_for_status()
    catalogo = {p["id_producto"]: Decimal(str(p["precio_lista"])) for p in r.json()}
    faltan = [i for i in ids if i not in catalogo]
    if faltan:
        raise HTTPException(400, f"Productos no disponibles: {faltan}.")
    return catalogo


@app.post("/api/ventas/checkout")
def checkout(datos: Checkout):
    if datos.solicitud is None:
        return _procesar_checkout(datos)
    with db.conexion() as conexion:
        bloqueo = conexion.execute(
            "SELECT pg_try_advisory_xact_lock(hashtextextended(%s, 0)) AS disponible",
            (f"checkout:{datos.solicitud}",),
        ).fetchone()
        if not bloqueo["disponible"]:
            raise HTTPException(409, "Esta solicitud se está procesando. Vuelve a consultar en unos segundos.")
        anterior = conexion.execute(
            "SELECT respuesta FROM ventas.checkout_solicitudes WHERE id_solicitud=%s",
            (datos.solicitud,),
        ).fetchone()
        if anterior:
            return anterior["respuesta"]
        return _procesar_checkout(datos, conexion)


def _procesar_checkout(datos: Checkout, conexion=None):
    try:
        precios = _precios([it.id_producto for it in datos.items])
        cobertura = _sedes_venta(datos.ciudad_entrega)
        if datos.id_sede is not None:
            cobertura = [s for s in cobertura if s["id_sede"] == datos.id_sede]
            if not cobertura:
                raise HTTPException(422, "La sede no atiende la ciudad de entrega.")
        if datos.modalidad != "TOTAL" and datos.id_sede is None:
            raise HTTPException(422, "Selecciona una sede para registrar un saldo pendiente.")
        plan, reabastos = _asignar_sedes(datos.items, cobertura)
        for sede, info in plan.items():
            vendedores = _vendedores(sede)
            vendedor = next((v for v in vendedores if datos.id_empleado is None
                             or v["id_empleado"] == datos.id_empleado), None)
            if vendedor is None:
                raise HTTPException(422, "El vendedor debe estar activo y pertenecer a la sede.")
            info["id_empleado"] = vendedor["id_empleado"]
        sede_principal = cobertura[0]["id_sede"]
        total = sum(Decimal(str(precios[it.id_producto])) * it.cantidad for it in datos.items)
        valor_pago = {"TOTAL": total, "PARCIAL": datos.abono, "PENDIENTE": Decimal("0")}[datos.modalidad]
        if datos.modalidad == "PARCIAL" and valor_pago >= total:
            raise HTTPException(422, "El abono debe ser menor que el total de la compra.")
        id_cliente = _resolver_cliente(datos.cliente, datos.ciudad_entrega,
                                       datos.direccion_entrega)
    except httpx.HTTPError as error:
        logger.warning("No se pudo preparar el checkout: %s", type(error).__name__)
        raise HTTPException(503, "No se pudo conectar con un servicio de la compra.") from error

    # 0) Si falta stock en las sedes de venta, traerlo del CD por transferencia.
    id_transf = None
    if reabastos:
        try:
            id_transf = _reabastecer(sede_principal, reabastos)
        except HTTPException:
            raise
        except httpx.HTTPError as error:
            raise HTTPException(503, "Inventarios no está disponible.") from error

    def compensar_todo(descontado):
        _compensar(descontado)
        if id_transf is not None:
            _revertir_reabasto(sede_principal, reabastos, id_transf)

    # 1) Descontar stock por sede. Si una sede falla, compensar lo ya hecho.
    descontado: dict[int, list] = {}
    try:
        for id_sede, info in plan.items():
            _descontar(id_sede, info["lineas"])
            descontado[id_sede] = info["lineas"]
    except HTTPException:
        compensar_todo(descontado)
        raise
    except httpx.HTTPError as error:
        compensar_todo(descontado)
        raise HTTPException(503, "Inventarios no está disponible.") from error

    # La compra pendiente reserva existencias y deja el importe por cobrar.
    clave = f"checkout-{uuid.uuid4().hex}"
    try:
        pago = (_autorizar_pago(clave, float(valor_pago), datos.tarjeta) if valor_pago else
                {"estado": "PENDIENTE", "referencia": clave})
    except Exception:
        compensar_todo(descontado)
        raise

    if valor_pago and pago["estado"] != "APROBADO":
        compensar_todo(descontado)
        return {"estado": "RECHAZADO", "motivo": pago.get("motivo"),
                "referencia_pago": pago["referencia"]}

    estado = "CONFIRMADO" if valor_pago == total and pago["estado"] == "APROBADO" else "PENDIENTE"
    try:
        with (nullcontext(conexion) if conexion is not None else db.conexion()) as transaccion:
            pedidos = _registrar_pedidos(datos, plan, precios, id_cliente, pago, estado, valor_pago, transaccion)
            respuesta = {"estado": estado, "referencia_pago": pago["referencia"],
                         "marca": pago.get("marca"), "ultimos4": pago.get("ultimos4"),
                         "total": float(total), "pagado": float(valor_pago),
                         "saldo": float(total - valor_pago), "pedidos": pedidos,
                         "reabastecimiento": id_transf}
            if datos.solicitud is not None:
                transaccion.execute(
                    "INSERT INTO ventas.checkout_solicitudes (id_solicitud, respuesta) VALUES (%s, %s)",
                    (datos.solicitud, Jsonb(jsonable_encoder(respuesta))),
                )
                transaccion.commit()
    except HTTPException:
        compensar_todo(descontado)
        raise
    except Exception as error:
        compensar_todo(descontado)
        logger.error("No se pudo persistir checkout (%s)", type(error).__name__)
        raise HTTPException(500, "No se pudo registrar el pedido.") from error

    return respuesta


def _registrar_pedidos(datos, plan, precios, id_cliente, pago, estado, valor_pago, conexion):
    # Los pedidos, sus líneas y los pagos se confirman en una sola transacción de Ventas.
    resultado = []
    ahora = datetime.now(timezone.utc)
    for id_sede, info in sorted(plan.items()):
        conexion.execute("SELECT pg_advisory_xact_lock(447801, %s)", (id_sede,))
        lineas = info["lineas"]
        # Varias entradas pueden referir el mismo producto (stock propio +
        # reabastecido del CD). Se consolidan para una sola fila de detalle.
        por_producto: dict[int, int] = {}
        for l in lineas:
            por_producto[l["id_producto"]] = por_producto.get(l["id_producto"], 0) + l["cantidad"]
        siguiente = conexion.execute(
            "SELECT COALESCE(max(id_pedido), 0) + 1 AS n FROM ventas.pedidos_venta WHERE id_sede = %s",
            (id_sede,)).fetchone()["n"]
        subtotal = sum(precios[p] * c for p, c in por_producto.items())
        conexion.execute("""
            INSERT INTO ventas.pedidos_venta
                (id_sede, id_pedido, id_almacen, id_cliente, id_empleado,
                 fecha_pedido, estado, total_registrado, canal,
                 ciudad_entrega, direccion_entrega)
            VALUES (%(sede)s, %(ped)s, %(alm)s, %(cli)s, %(emp)s, %(fecha)s,
                    %(estado)s, %(total)s, 'TIENDA', %(ciudad)s, %(dir)s)
        """, {"sede": id_sede, "ped": siguiente, "alm": info["id_almacen"],
              "cli": id_cliente, "emp": info["id_empleado"], "estado": estado,
              "fecha": ahora, "total": subtotal,
              "ciudad": datos.ciudad_entrega, "dir": datos.direccion_entrega})
        for id_producto, cantidad in por_producto.items():
            conexion.execute("""
                INSERT INTO ventas.detalle_pedido
                    (id_sede, id_pedido, id_producto, cantidad, precio_unitario)
                VALUES (%s, %s, %s, %s, %s)
            """, (id_sede, siguiente, id_producto, cantidad, precios[id_producto]))
        conexion.execute("""
            INSERT INTO ventas.pagos
                (id_sede, id_pedido, referencia_pago, fecha_pago, valor,
                 medio_pago, estado)
            VALUES (%s, %s, %s, %s, %s, 'TARJETA', %s)
        """, (id_sede, siguiente, f"{pago['referencia']}-S{id_sede}", ahora,
              valor_pago if datos.modalidad == "PARCIAL" else subtotal,
              "PENDIENTE" if datos.modalidad == "PENDIENTE" else "CONFIRMADO"))
        resultado.append({"id_sede": id_sede, "id_pedido": siguiente,
                          "subtotal": subtotal, "id_empleado": info["id_empleado"],
                          "lineas": [{"id_producto": p, "cantidad": c}
                                     for p, c in por_producto.items()]})
    return resultado


@app.get("/api/ventas/pedidos")
def pedidos(sede_id: int | None = Query(default=None, gt=0), cuenta=Depends(lectura)):
    # Para un vendedor, la sede del token manda sobre el filtro de la web.
    sede = cuenta.alcance(sede_id)
    # Agrupamos productos y pagos por separado para evitar filas duplicadas.
    return db.consultar("""
        SELECT v.id_sede, v.id_pedido, v.id_cliente, v.fecha_pedido::date, v.estado,
               v.total_registrado, COALESCE(d.lineas, '[]') AS lineas,
               COALESCE(p.pagos, '[]') AS pagos
        FROM ventas.pedidos_venta v
        LEFT JOIN LATERAL (
            SELECT jsonb_agg(jsonb_build_object(
                'id_producto', d.id_producto, 'cantidad', d.cantidad, 'precioUnitario', d.precio_unitario
            ) ORDER BY d.id_producto) AS lineas
            FROM ventas.detalle_pedido d WHERE (d.id_sede,d.id_pedido)=(v.id_sede,v.id_pedido)
        ) d ON true
        LEFT JOIN LATERAL (
            SELECT jsonb_agg(jsonb_build_object(
                'referencia', p.referencia_pago, 'fecha', p.fecha_pago::date,
                'medio', p.medio_pago, 'valor', p.valor, 'estado', p.estado
            ) ORDER BY p.id_pago) AS pagos
            FROM ventas.pagos p WHERE (p.id_sede,p.id_pedido)=(v.id_sede,v.id_pedido)
        ) p ON true
        WHERE %s::int IS NULL OR v.id_sede=%s
        ORDER BY v.fecha_pedido DESC, v.id_sede, v.id_pedido
    """, (sede, sede))


@app.get("/api/ventas/devoluciones")
def devoluciones(cuenta=Depends(permitir(*GLOBAL))):
    return db.consultar("""
        SELECT r.id_devolucion, r.id_sede, r.id_pedido, r.estado, r.motivo,
               d.id_producto, d.cantidad, d.condicion_producto
        FROM ventas.devoluciones r JOIN ventas.detalle_devolucion d
          USING (id_devolucion, id_sede, id_pedido)
        ORDER BY r.fecha_solicitud DESC, r.id_devolucion, d.id_producto
    """)
