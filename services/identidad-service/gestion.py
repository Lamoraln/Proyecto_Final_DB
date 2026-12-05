"""Operaciones de mantenimiento del panel sobre recursos explícitos."""
from dataclasses import dataclass

from argon2 import PasswordHasher
from fastapi import Depends, HTTPException, Query
from psycopg import sql

from comun import almacenes_autorizados, sesion

ADMIN = "ADMINISTRADOR"
INVENTARIO = "RESP_INVENTARIO"
COMPRAS = "RESP_COMPRAS"
VENTAS = "VENDEDOR"


@dataclass(frozen=True)
class Recurso:
    claves: str
    alta: str
    edicion: str
    rol: str = ADMIN
    sede: str | None = None
    baja: bool = False


RECURSOS = {
    "catalogo": {
        "sedes": Recurso("id_sede", "id_sede codigo_sede nombre ciudad departamento direccion telefono tipo_sede estado", "codigo_sede nombre ciudad departamento direccion telefono tipo_sede estado"),
        "almacenes": Recurso("id_almacen", "id_sede codigo_almacen nombre tipo_almacen capacidad estado", "codigo_almacen nombre tipo_almacen capacidad estado"),
        "categorias": Recurso("id_categoria", "id_categoria_padre nombre descripcion estado", "id_categoria_padre nombre descripcion estado"),
        "productos": Recurso("id_producto", "sku nombre descripcion id_categoria unidad_medida precio_lista marca estado", "sku nombre descripcion id_categoria unidad_medida precio_lista marca estado"),
        "proveedores": Recurso("id_proveedor", "identificacion tipo_identificacion razon_social ciudad direccion correo telefono estado", "identificacion tipo_identificacion razon_social ciudad direccion correo telefono estado"),
        "clientes": Recurso("id_cliente", "tipo_documento num_documento nombre_completo correo telefono direccion ciudad tipo_cliente estado", "tipo_documento num_documento nombre_completo correo telefono direccion ciudad tipo_cliente estado"),
        "producto_proveedor": Recurso("id_producto id_proveedor", "id_producto id_proveedor costo_referencia plazo_entrega_dias proveedor_preferido", "costo_referencia plazo_entrega_dias proveedor_preferido", baja=True),
    },
    "inventarios": {
        "inventarios": Recurso("id_sede id_almacen id_producto", "id_sede id_almacen id_producto existencia_actual stock_minimo", "existencia_actual stock_minimo", INVENTARIO, "id_sede", True),
        "transferencias": Recurso("id_transferencia", "id_almacen_origen id_almacen_destino fecha_solicitud fecha_despacho fecha_recepcion estado observaciones", "fecha_despacho fecha_recepcion estado observaciones", INVENTARIO, "id_almacen_origen", True),
        "detalle_transferencia": Recurso("id_transferencia id_producto", "id_transferencia id_producto cantidad_enviada cantidad_recibida", "cantidad_enviada cantidad_recibida", INVENTARIO, "transferencia", True),
    },
    "compras": {
        "ordenes_compra": Recurso("id_orden_compra", "id_proveedor id_almacen_destino id_empleado fecha_orden fecha_estimada estado observaciones", "fecha_estimada estado observaciones", COMPRAS, "id_almacen_destino", True),
        "detalle_orden_compra": Recurso("id_orden_compra id_producto", "id_orden_compra id_producto cantidad_solicitada costo_unitario", "cantidad_solicitada costo_unitario", COMPRAS, "orden", True),
        "recepciones_compra": Recurso("id_recepcion", "id_orden_compra fecha_recepcion estado observaciones", "fecha_recepcion estado observaciones", COMPRAS, "orden", True),
        "detalle_recepcion": Recurso("id_recepcion id_producto", "id_recepcion id_producto cantidad_recibida", "cantidad_recibida", COMPRAS, "recepcion", True),
    },
    "ventas": {
        "pedidos_venta": Recurso("id_sede id_pedido", "id_sede id_pedido id_almacen id_cliente id_empleado fecha_pedido estado observaciones", "estado observaciones", VENTAS, "id_sede", True),
        "detalle_pedido": Recurso("id_sede id_pedido id_producto", "id_sede id_pedido id_producto cantidad precio_unitario", "cantidad precio_unitario", VENTAS, "id_sede", True),
        "pagos": Recurso("id_pago", "id_sede id_pedido referencia_pago fecha_pago valor medio_pago estado", "estado", VENTAS, "id_sede", True),
        "devoluciones": Recurso("id_devolucion", "id_sede id_pedido fecha_solicitud motivo estado", "motivo estado", baja=True),
        "detalle_devolucion": Recurso("id_devolucion id_producto", "id_devolucion id_producto id_sede id_pedido cantidad condicion_producto", "cantidad condicion_producto", baja=True),
    },
    "identidad": {
        "empleados": Recurso("id_empleado", "id_sede tipo_documento num_documento nombre_completo cargo correo telefono fecha_contratacion estado", "nombre_completo cargo correo telefono estado"),
        "usuarios": Recurso("id_usuario", "id_empleado nombre_usuario rol estado contrasena", "rol estado contrasena"),
    },
}


def formato_columnas(campos):
    return sql.SQL(", ").join(map(sql.Identifier, campos))


def alcance(conexion, regla, fila, cuenta, almacenes):
    if cuenta.rol == ADMIN:
        return
    if regla == "id_sede":
        cuenta.alcance(fila.get("id_sede"))
        if "id_almacen" in fila and fila["id_almacen"] not in almacenes:
            raise HTTPException(403, "El almacén está fuera de tu alcance.")
        return
    consultas = {
        "orden": ("SELECT id_almacen_destino AS almacen FROM compras.ordenes_compra WHERE id_orden_compra=%s", "id_orden_compra"),
        "recepcion": ("""SELECT o.id_almacen_destino AS almacen FROM compras.recepciones_compra r
                        JOIN compras.ordenes_compra o USING (id_orden_compra) WHERE r.id_recepcion=%s""", "id_recepcion"),
        "transferencia": ("SELECT id_almacen_origen AS almacen FROM inventarios.transferencias WHERE id_transferencia=%s", "id_transferencia"),
    }
    if regla in consultas:
        consulta, clave = consultas[regla]
        padre = conexion.execute(consulta, (fila.get(clave),)).fetchone()
        almacen = padre["almacen"] if padre else None
    else:
        almacen = fila.get(regla)
    if almacen not in almacenes:
        raise HTTPException(403, "El registro está fuera de tus almacenes autorizados.")


def alcance_lectura(regla, cuenta, almacenes):
    if cuenta.rol == ADMIN:
        return sql.SQL("TRUE"), ()
    condiciones = {
        "id_sede": ("id_sede = %s", cuenta.sede),
        "id_almacen_destino": ("id_almacen_destino = ANY(%s)", almacenes),
        "id_almacen_origen": ("id_almacen_origen = ANY(%s)", almacenes),
        "orden": ("id_orden_compra IN (SELECT id_orden_compra FROM compras.ordenes_compra WHERE id_almacen_destino = ANY(%s))", almacenes),
        "recepcion": ("""id_recepcion IN (SELECT id_recepcion FROM compras.recepciones_compra
                      JOIN compras.ordenes_compra USING (id_orden_compra) WHERE id_almacen_destino = ANY(%s))""", almacenes),
        "transferencia": ("id_transferencia IN (SELECT id_transferencia FROM inventarios.transferencias WHERE id_almacen_origen = ANY(%s))", almacenes),
    }
    condicion, valor = condiciones[regla]
    return sql.SQL(condicion), (valor,)


def montar_gestion(app, db, esquema):
    recursos = RECURSOS[esquema]
    ruta = f"/api/{esquema}/gestion"

    def autorizar(nombre, cuenta):
        recurso = recursos.get(nombre)
        if recurso is None:
            raise HTTPException(404, "Recurso de gestión desconocido.")
        if cuenta.rol not in (ADMIN, recurso.rol):
            raise HTTPException(403, "Tu rol no puede gestionar este recurso.")
        return recurso

    @app.get(ruta)
    def opciones(cuenta=Depends(sesion)):
        return {
            nombre: {"claves": r.claves.split(), "alta": r.alta.split(),
                     "edicion": r.edicion.split(), "baja": r.baja and cuenta.rol == ADMIN}
            for nombre, r in recursos.items() if cuenta.rol in (ADMIN, r.rol)
        }

    @app.get(ruta + "/{nombre}")
    def registros(nombre: str, pagina: int = Query(1, ge=1, le=100000), cuenta=Depends(sesion)):
        r = autorizar(nombre, cuenta)
        campos = columnas_visibles(r)
        almacenes = obtener_almacenes(db, r, cuenta, lectura=True)
        filtro, valores = alcance_lectura(r.sede, cuenta, almacenes)
        consulta = sql.SQL("SELECT {} FROM {} WHERE {} ORDER BY {} LIMIT 51 OFFSET %s").format(
            formato_columnas(campos), sql.Identifier(esquema, nombre), filtro,
            formato_columnas(r.claves.split()))
        filas = db.consultar(consulta, (*valores, (pagina - 1) * 50))
        return {"filas": filas[:50], "siguiente": len(filas) > 50}

    def escribir(nombre, cuenta, operacion, datos=None, clave=None):
        r = autorizar(nombre, cuenta)
        if operacion == "DELETE" and (cuenta.rol != ADMIN or not r.baja):
            raise HTTPException(403, "Tu rol no puede eliminar este registro.")
        valores = validar_cuerpo(r, operacion, datos)
        if esquema == "catalogo" and any(
            isinstance(valor, str) and ("<" in valor or ">" in valor)
            for campo, valor in valores.items() if campo in {"nombre", "sku"}
        ):
            raise HTTPException(422, "El nombre y el SKU deben escribirse como texto sin etiquetas.")
        claves = r.claves.split()
        columnas = formato_columnas(columnas_visibles(r))
        tabla = sql.Identifier(esquema, nombre)
        filtro = sql.SQL(" AND ").join(sql.SQL("{} = %s").format(sql.Identifier(c)) for c in claves)
        parametros = leer_clave(clave, claves)
        if r.sede == "id_sede":
            sede_solicitada = (parametros[claves.index("id_sede")]
                               if parametros and "id_sede" in claves else valores.get("id_sede"))
            cuenta.alcance(sede_solicitada)
        almacenes = obtener_almacenes(db, r, cuenta)
        with db.conexion() as conexion:
            fila = valores
            if operacion != "INSERT":
                fila = conexion.execute(
                    sql.SQL("SELECT {} FROM {} WHERE {} FOR UPDATE").format(columnas, tabla, filtro),
                    parametros).fetchone()
                if fila is None:
                    raise HTTPException(404, "Registro no encontrado.")
            alcance(conexion, r.sede, fila, cuenta, almacenes)
            if esquema == "identidad" and nombre == "usuarios":
                if fila.get("id_usuario") == cuenta.id and {"rol", "estado"} & valores.keys():
                    raise HTTPException(409, "Otra cuenta administrativa debe cambiar tu rol o estado.")
            if esquema == "identidad" and nombre == "empleados" and "estado" in valores:
                if cuenta.empleado is not None and fila.get("id_empleado") == cuenta.empleado:
                    raise HTTPException(409, "Otra cuenta administrativa debe cambiar tu estado.")
            if nombre == "ordenes_compra" and operacion == "INSERT" and cuenta.rol == COMPRAS:
                if cuenta.empleado is None:
                    raise HTTPException(409, "Inicia sesión nuevamente para registrar una orden.")
                valores["id_empleado"] = cuenta.empleado
            if esquema == "ventas":
                preparar_venta(conexion, nombre, operacion, fila, valores, cuenta)
            if nombre == "inventarios":
                valores["fecha_actualizacion"] = "now"
            if operacion == "INSERT":
                consulta = sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
                    tabla, formato_columnas(valores), sql.SQL(", ").join(sql.Placeholder() for _ in valores))
                parametros = tuple(valores.values())
            elif operacion == "UPDATE":
                asignaciones = sql.SQL(", ").join(
                    sql.SQL("{} = %s").format(sql.Identifier(c)) for c in valores)
                consulta = sql.SQL("UPDATE {} SET {} WHERE {}").format(tabla, asignaciones, filtro)
                parametros = (*valores.values(), *parametros)
            else:
                consulta = sql.SQL("DELETE FROM {} WHERE {}").format(tabla, filtro)
            resultado = conexion.execute(
                consulta + sql.SQL(" RETURNING ") + columnas, parametros).fetchone()
            if nombre == "detalle_pedido":
                actualizar_total(conexion, fila)
            if nombre == "pagos":
                comprobar_saldo(conexion, fila)
                confirmar_pedido_tienda(conexion, fila)
            return resultado

    @app.post(ruta + "/{nombre}", status_code=201)
    def crear(nombre: str, datos: dict, cuenta=Depends(sesion)):
        return escribir(nombre, cuenta, "INSERT", datos)

    @app.patch(ruta + "/{nombre}/{clave}")
    def editar(nombre: str, clave: str, datos: dict, cuenta=Depends(sesion)):
        return escribir(nombre, cuenta, "UPDATE", datos, clave)

    @app.delete(ruta + "/{nombre}/{clave}")
    def borrar(nombre: str, clave: str, cuenta=Depends(sesion)):
        return escribir(nombre, cuenta, "DELETE", clave=clave)


def columnas_visibles(r):
    return list(dict.fromkeys((r.claves + " " + r.alta).replace(" contrasena", "").split()))


def validar_cuerpo(r, operacion, datos):
    campos = (r.alta if operacion == "INSERT" else r.edicion).split()
    valores = dict(datos or {})
    if operacion != "DELETE" and (not valores or set(valores) - set(campos)):
        raise HTTPException(422, "Envía únicamente los campos editables del recurso.")
    for campo, valor in valores.items():
        if type(valor) not in (str, int, float, bool, type(None)):
            raise HTTPException(422, f"Valor inválido para {campo}.")
        if campo.startswith("id_") and valor is not None and (
            type(valor) is not int or not 0 < valor <= 2147483647
        ):
            raise HTTPException(422, f"{campo} debe ser un entero positivo.")
    if "contrasena" in valores:
        clave = valores.pop("contrasena")
        if not isinstance(clave, str) or not 8 <= len(clave) <= 256:
            raise HTTPException(422, "La contraseña debe tener de 8 a 256 caracteres.")
        valores["password_hash"] = PasswordHasher().hash(clave)
    return valores


def leer_clave(clave, campos):
    if clave is None:
        return ()
    partes = clave.split("-")
    if len(partes) != len(campos) or any(
        not p.isascii() or not p.isdecimal() or len(p) > 10 or not 0 < int(p) <= 2147483647
        for p in partes
    ):
        raise HTTPException(422, "Identificador inválido.")
    return tuple(map(int, partes))


def obtener_almacenes(db, r, cuenta, lectura=False):
    if cuenta.rol == ADMIN or (lectura and r.sede == "id_sede"):
        return None
    if r.sede == "id_sede" and r.rol == VENTAS and "id_almacen" not in r.alta.split():
        return None
    return almacenes_autorizados(cuenta, db.config)


def preparar_venta(conexion, nombre, operacion, fila, valores, cuenta):
    if nombre == "pedidos_venta" and operacion == "INSERT":
        if cuenta.rol == VENTAS:
            if cuenta.empleado is None:
                raise HTTPException(409, "Inicia sesión nuevamente para registrar un pedido.")
            valores["id_empleado"] = cuenta.empleado
        if valores.get("estado") != "PENDIENTE":
            raise HTTPException(422, "Un pedido nuevo debe comenzar como PENDIENTE.")
        valores["total_registrado"] = 0
        return
    if nombre not in ("pedidos_venta", "detalle_pedido", "pagos"):
        return
    pedido = conexion.execute("""
        SELECT estado, canal FROM ventas.pedidos_venta WHERE id_sede=%s AND id_pedido=%s FOR UPDATE
    """, (fila.get("id_sede"), fila.get("id_pedido"))).fetchone()
    if pedido is None:
        raise HTTPException(422, "Selecciona un pedido existente.")
    if pedido["canal"] == "TIENDA":
        cobro = (nombre == "pagos" and pedido["estado"] == "PENDIENTE"
                 and valores.get("estado") == "CONFIRMADO"
                 and (operacion == "INSERT" or (operacion == "UPDATE" and fila["estado"] == "PENDIENTE")))
        if not cobro:
            raise HTTPException(409, "En pedidos de tienda solo se pueden registrar cobros pendientes.")
        if operacion == "INSERT" and conexion.execute("""
            SELECT 1 FROM ventas.pagos WHERE (id_sede,id_pedido)=(%s,%s) AND estado='PENDIENTE'
        """, (fila["id_sede"], fila["id_pedido"])).fetchone():
            raise HTTPException(409, "Confirma el registro de pago pendiente que ya existe.")

    if nombre == "pedidos_venta":
        if operacion == "DELETE" and pedido["estado"] not in ("PENDIENTE", "CANCELADO"):
            raise HTTPException(409, "Solo puedes eliminar pedidos pendientes o cancelados.")
        if operacion == "UPDATE" and "estado" in valores:
            siguiente = valores["estado"]
            transiciones = {
                "PENDIENTE": {"CONFIRMADO", "CANCELADO"},
                "CONFIRMADO": {"COMPLETADO", "CANCELADO"},
                "COMPLETADO": set(),
                "CANCELADO": set(),
            }
            if siguiente != pedido["estado"] and siguiente not in transiciones[pedido["estado"]]:
                raise HTTPException(409, "Esa transición de estado no está permitida.")
            if siguiente in ("CONFIRMADO", "COMPLETADO") and not conexion.execute("""
                SELECT 1 FROM ventas.detalle_pedido WHERE id_sede=%s AND id_pedido=%s LIMIT 1
            """, (fila["id_sede"], fila["id_pedido"])).fetchone():
                raise HTTPException(409, "Agrega al menos un producto al pedido.")
            if siguiente == "CANCELADO" and conexion.execute("""
                SELECT 1 FROM ventas.pagos WHERE id_sede=%s AND id_pedido=%s AND estado='CONFIRMADO' LIMIT 1
            """, (fila["id_sede"], fila["id_pedido"])).fetchone():
                raise HTTPException(409, "El pedido tiene pagos confirmados.")
    if nombre == "detalle_pedido" and pedido["estado"] != "PENDIENTE":
        raise HTTPException(409, "Solo puedes cambiar el detalle de un pedido pendiente.")
    if nombre == "pagos" and pedido["estado"] == "CANCELADO":
        raise HTTPException(409, "El pedido está cancelado.")


def actualizar_total(conexion, fila):
    conexion.execute("""
        UPDATE ventas.pedidos_venta p SET total_registrado = (
            SELECT COALESCE(sum(d.cantidad*d.precio_unitario), 0)
            FROM ventas.detalle_pedido d WHERE (d.id_sede,d.id_pedido)=(p.id_sede,p.id_pedido)
        ) WHERE p.id_sede=%s AND p.id_pedido=%s
    """, (fila["id_sede"], fila["id_pedido"]))
    comprobar_saldo(conexion, fila)


def comprobar_saldo(conexion, fila):
    excedido = conexion.execute("""
        SELECT COALESCE((SELECT sum(g.valor) FROM ventas.pagos g
            WHERE (g.id_sede,g.id_pedido)=(p.id_sede,p.id_pedido) AND g.estado='CONFIRMADO'), 0)
            > p.total_registrado AS excedido
        FROM ventas.pedidos_venta p WHERE p.id_sede=%s AND p.id_pedido=%s
    """, (fila["id_sede"], fila["id_pedido"])).fetchone()
    if excedido["excedido"]:
        raise HTTPException(409, "Los pagos confirmados superarían el total del pedido.")

def confirmar_pedido_tienda(conexion, fila):
    conexion.execute("""
        UPDATE ventas.pedidos_venta p SET estado='CONFIRMADO'
        WHERE (id_sede, id_pedido)=(%s,%s) AND canal='TIENDA' AND estado='PENDIENTE'
          AND total_registrado = (SELECT sum(valor) FROM ventas.pagos g
              WHERE (g.id_sede,g.id_pedido)=(p.id_sede,p.id_pedido) AND g.estado='CONFIRMADO')
    """, (fila["id_sede"], fila["id_pedido"]))
