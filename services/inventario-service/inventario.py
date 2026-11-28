import os

from fastapi import Depends, Header, HTTPException, Query
from pydantic import BaseModel, Field

from comun import BaseDatos, GLOBAL, almacenes_autorizados, permitir, servicio

db = BaseDatos(__file__, "db_inventario")
app = servicio("Inventarios y Transferencias", db)
lectura = permitir(*GLOBAL, "RESP_INVENTARIO")
escritura = permitir("ADMINISTRADOR", "RESP_INVENTARIO")


# =========================================================================
# MOVIMIENTOS INTERNOS DE STOCK (servicio a servicio, no públicos)
# Ventas llama a estos endpoints durante el checkout para descontar o
# devolver existencias. No usan sesión de empleado: se autentican con un
# secreto compartido entre servicios y no se exponen por la pasarela pública.
# =========================================================================

def servicio_interno(x_servicio_interno: str = Header(default="")):
    esperado = db.config.get("SECRETO_INTERNO") or os.getenv("SECRETO_INTERNO")
    if not esperado:
        # Sin secreto configurado, el canal interno queda cerrado por seguridad.
        raise HTTPException(503, "El canal interno de inventario no está configurado.")
    if x_servicio_interno != esperado:
        raise HTTPException(401, "Credencial de servicio interno inválida.")
    return True


class LineaStock(BaseModel):
    id_almacen: int = Field(gt=0)
    id_producto: int = Field(gt=0)
    cantidad: int = Field(gt=0, le=2147483647)


class MovimientoStock(BaseModel):
    id_sede: int = Field(gt=0)
    lineas: list[LineaStock] = Field(min_length=1)


@app.post("/api/inventarios/interno/descontar")
def descontar_stock(movimiento: MovimientoStock, _=Depends(servicio_interno)):
    # Todas las líneas de la sede se descuentan en una sola transacción: si
    # una no tiene stock suficiente, la transacción completa se revierte y no
    # queda un descuento parcial.
    with db.conexion() as conexion:
        aplicadas = []
        for linea in movimiento.lineas:
            fila = conexion.execute("""
                UPDATE inventarios.inventarios
                   SET existencia_actual = existencia_actual - %(cant)s,
                       fecha_actualizacion = now()
                 WHERE id_sede = %(sede)s AND id_almacen = %(alm)s
                   AND id_producto = %(prod)s
                   AND existencia_actual >= %(cant)s
                RETURNING id_producto, existencia_actual AS existencia
            """, {"cant": linea.cantidad, "sede": movimiento.id_sede,
                  "alm": linea.id_almacen, "prod": linea.id_producto}).fetchone()
            if fila is None:
                # Ni existe el registro ni hay stock suficiente: aborta la sede.
                raise HTTPException(409, "Stock insuficiente para una o más líneas.")
            aplicadas.append({"id_almacen": linea.id_almacen, **fila})
    return {"id_sede": movimiento.id_sede, "descontadas": aplicadas}


@app.post("/api/inventarios/interno/compensar")
def compensar_stock(movimiento: MovimientoStock, _=Depends(servicio_interno)):
    # Devuelve a existencias un descuento previo (compensación ante fallo de
    # pago o de un paso posterior). Es idempotente por intención de uso: solo
    # debe invocarse una vez por descuento, desde el orquestador de Ventas.
    with db.conexion() as conexion:
        restituidas = []
        for linea in movimiento.lineas:
            fila = conexion.execute("""
                UPDATE inventarios.inventarios
                   SET existencia_actual = existencia_actual + %(cant)s,
                       fecha_actualizacion = now()
                 WHERE id_sede = %(sede)s AND id_almacen = %(alm)s
                   AND id_producto = %(prod)s
                RETURNING id_producto, existencia_actual AS existencia
            """, {"cant": linea.cantidad, "sede": movimiento.id_sede,
                  "alm": linea.id_almacen, "prod": linea.id_producto}).fetchone()
            if fila is None:
                raise HTTPException(404, "No existe el registro de inventario a compensar.")
            restituidas.append({"id_almacen": linea.id_almacen, **fila})
    return {"id_sede": movimiento.id_sede, "restituidas": restituidas}


@app.get("/api/inventarios/interno/existencias")
def existencias_internas(id_sede: int = Query(gt=0), id_producto: int = Query(gt=0),
                         _=Depends(servicio_interno)):
    # Ventas consulta existencias por sede/producto para decidir la asignación.
    return db.consultar("""
        SELECT id_sede, id_almacen, id_producto,
               existencia_actual AS existencia
        FROM inventarios.inventarios
        WHERE id_sede = %s AND id_producto = %s AND existencia_actual > 0
        ORDER BY existencia_actual DESC, id_almacen
    """, (id_sede, id_producto))


@app.get("/api/inventarios")
def listar_inventario(sede_id: int = Query(gt=0), cuenta=Depends(lectura)):
    # La API valida la sede aunque alguien cambie el ID en la URL.
    filas = db.consultar("""
        SELECT id_sede, id_almacen, id_producto,
               existencia_actual AS existencia, stock_minimo AS minimo
        FROM inventarios.inventarios WHERE id_sede = %s
        ORDER BY id_producto, id_almacen
    """, (cuenta.alcance(sede_id),))
    editable = db.config.get("INVENTARIO_ESCRITURA") == "1" and cuenta.rol in ("ADMINISTRADOR", "RESP_INVENTARIO")
    return [{**fila, "editable": editable} for fila in filas]


class Minimo(BaseModel):
    minimo: int = Field(ge=0, le=2147483647)


@app.patch("/api/inventarios/{sede}/{almacen}/{producto}/minimo")
def actualizar_minimo(sede: int, almacen: int, producto: int, datos: Minimo,
                      cuenta=Depends(escritura)):
    # La edición del mínimo solo se habilita con la opción del servicio.
    if db.config.get("INVENTARIO_ESCRITURA") != "1":
        raise HTTPException(403, "La escritura de inventario está deshabilitada.")
    rows = db.consultar("""
        UPDATE inventarios.inventarios SET stock_minimo = %s, fecha_actualizacion = now()
        WHERE id_sede = %s AND id_almacen = %s AND id_producto = %s
        RETURNING stock_minimo AS minimo
    """, (datos.minimo, cuenta.alcance(sede), almacen, producto))
    if not rows:
        raise HTTPException(404, "No existe el registro de inventario solicitado.")
    return rows[0]


@app.get("/api/inventarios/transferencias")
def transferencias(cuenta=Depends(lectura)):
    # El traslado se puede consultar si uno de sus extremos queda dentro del alcance.
    almacenes = almacenes_autorizados(cuenta, db.config)
    return db.consultar("""
        SELECT t.id_transferencia, t.id_almacen_origen, t.id_almacen_destino,
               t.fecha_despacho::date, t.fecha_recepcion::date, t.estado,
               COALESCE(jsonb_agg(jsonb_build_object(
                   'id_producto', d.id_producto, 'enviada', d.cantidad_enviada,
                   'recibida', d.cantidad_recibida
               ) ORDER BY d.id_producto) FILTER (WHERE d.id_producto IS NOT NULL), '[]') AS productos
        FROM inventarios.transferencias t
        LEFT JOIN inventarios.detalle_transferencia d USING (id_transferencia)
        WHERE %s::int[] IS NULL OR t.id_almacen_origen = ANY(%s) OR t.id_almacen_destino = ANY(%s)
        GROUP BY t.id_transferencia ORDER BY t.fecha_solicitud DESC, t.id_transferencia DESC
    """, (almacenes, almacenes, almacenes))
