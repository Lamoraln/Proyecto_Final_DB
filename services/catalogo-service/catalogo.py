from fastapi import Depends, Header, HTTPException, Query
from pydantic import BaseModel, Field
import os
import urllib.error
import urllib.request

from comun import BaseDatos, permitir, servicio, sesion

from gestion import ADMIN, RECURSOS, montar_gestion

db = BaseDatos(__file__, "db_catalogo")
app = servicio("Catálogo y Terceros", db)
montar_gestion(app, db, "catalogo")
consultar = db.consultar


# =========================================================================
# CANAL INTERNO (servicio a servicio): cliente invitado de la tienda
# Ventas crea o reutiliza el cliente del checkout sin exponer escritura de
# clientes al público. Se autentica con el secreto compartido entre servicios.
# =========================================================================

def servicio_interno(x_servicio_interno: str = Header(default="")):
    esperado = db.config.get("SECRETO_INTERNO") or os.getenv("SECRETO_INTERNO")
    if not esperado:
        raise HTTPException(503, "El canal interno de catálogo no está configurado.")
    if x_servicio_interno != esperado:
        raise HTTPException(401, "Credencial de servicio interno inválida.")
    return True


class ClienteInvitado(BaseModel):
    tipo_documento: str = Field(min_length=1, max_length=20)
    num_documento: str = Field(min_length=1, max_length=30)
    nombre_completo: str = Field(min_length=1, max_length=150)
    correo: str | None = Field(default=None, max_length=100)
    telefono: str | None = Field(default=None, max_length=30)
    ciudad: str | None = Field(default=None, max_length=50)
    direccion: str | None = Field(default=None, max_length=150)


@app.post("/api/catalogo/interno/cliente")
def resolver_cliente(datos: ClienteInvitado, _=Depends(servicio_interno)):
    # Reutiliza el cliente por (tipo_documento, num_documento) o lo crea.
    with db.conexion() as conexion:
        fila = conexion.execute("""
            INSERT INTO catalogo.clientes
                (tipo_documento, num_documento, nombre_completo, correo,
                 telefono, ciudad, direccion, tipo_cliente, estado)
            VALUES (%(td)s, %(nd)s, %(nombre)s, %(correo)s, %(tel)s,
                    %(ciudad)s, %(dir)s, 'NATURAL', 'ACTIVO')
            ON CONFLICT (tipo_documento, num_documento) DO UPDATE
                SET nombre_completo = EXCLUDED.nombre_completo,
                    correo = COALESCE(EXCLUDED.correo, catalogo.clientes.correo),
                    telefono = COALESCE(EXCLUDED.telefono, catalogo.clientes.telefono),
                    ciudad = COALESCE(EXCLUDED.ciudad, catalogo.clientes.ciudad),
                    direccion = COALESCE(EXCLUDED.direccion, catalogo.clientes.direccion)
            RETURNING id_cliente
        """, {"td": datos.tipo_documento, "nd": datos.num_documento,
              "nombre": datos.nombre_completo, "correo": datos.correo,
              "tel": datos.telefono, "ciudad": datos.ciudad,
              "dir": datos.direccion}).fetchone()
    return {"id_cliente": fila["id_cliente"]}


# =========================================================================
# ENDPOINTS PÚBLICOS DE LA TIENDA (sin sesión)
# La web pública de clientes consulta catálogo y cobertura sin token. Son de
# solo lectura y exponen únicamente campos aptos para el cliente final.
# =========================================================================

@app.get("/api/catalogo/tienda/cobertura")
def cobertura_por_ciudad(ciudad: str = Query(min_length=1, max_length=50)):
    # Devuelve las sedes que atienden una ciudad en orden de prioridad.
    filas = consultar("""
        SELECT c.ciudad, c.zona, c.id_sede, c.prioridad,
               s.nombre AS sede, s.tipo_sede
        FROM catalogo.cobertura_zona AS c
        JOIN catalogo.sedes AS s ON s.id_sede = c.id_sede
        WHERE lower(c.ciudad) = lower(%s)
          AND c.estado = 'ACTIVA'
          AND s.estado = 'ACTIVA'
        ORDER BY c.prioridad, c.id_sede
    """, (ciudad.strip(),))
    if not filas:
        raise HTTPException(404, "No hay cobertura para la ciudad indicada.")
    return filas


@app.get("/api/catalogo/tienda/ciudades")
def ciudades_con_cobertura():
    # Lista de ciudades que la tienda puede atender, para el formulario de envío.
    return consultar("""
        SELECT DISTINCT ciudad
        FROM catalogo.cobertura_zona
        WHERE estado = 'ACTIVA'
        ORDER BY ciudad
    """)


@app.get("/api/catalogo/tienda/productos")
def catalogo_publico(categoria: int | None = Query(default=None, ge=1)):
    # Vitrina pública: solo productos activos, con precio de lista y categoría.
    return consultar("""
        SELECT p.id_producto, p.sku, p.nombre, p.descripcion, p.marca,
               p.unidad_medida, p.precio_lista,
               p.id_categoria, c.nombre AS categoria
        FROM catalogo.productos AS p
        LEFT JOIN catalogo.categorias AS c ON c.id_categoria = p.id_categoria
        WHERE p.estado = 'ACTIVO'
          AND (%(categoria)s::int IS NULL OR p.id_categoria = %(categoria)s::int)
        ORDER BY p.nombre, p.sku
    """, {"categoria": categoria})


@app.get("/api/catalogo/tienda/producto/{id_producto}")
def producto_publico(id_producto: int):
    filas = consultar("""
        SELECT p.id_producto, p.sku, p.nombre, p.descripcion, p.marca,
               p.unidad_medida, p.precio_lista,
               p.id_categoria, c.nombre AS categoria
        FROM catalogo.productos AS p
        LEFT JOIN catalogo.categorias AS c ON c.id_categoria = p.id_categoria
        WHERE p.id_producto = %s AND p.estado = 'ACTIVO'
    """, (id_producto,))
    if not filas:
        raise HTTPException(404, "El producto no existe o no está disponible.")
    return filas[0]


@app.get("/api/catalogo/tienda/categorias")
def categorias_publicas():
    # Solo categorías con al menos un producto activo, para la navegación.
    return consultar("""
        SELECT c.id_categoria, c.nombre,
               COUNT(p.id_producto) FILTER (WHERE p.estado = 'ACTIVO') AS disponibles
        FROM catalogo.categorias AS c
        JOIN catalogo.productos AS p ON p.id_categoria = c.id_categoria
        WHERE p.estado = 'ACTIVO'
        GROUP BY c.id_categoria, c.nombre
        ORDER BY c.nombre, c.id_categoria
    """)

@app.get("/api/catalogo/conexion")
def verificar_conexion(_=Depends(permitir("ADMINISTRADOR"))):
    return consultar("SELECT current_database() AS base")[0]


# Son datos de referencia que también usan las demás pantallas.
@app.get("/api/catalogo/sedes")
def listar_sedes(_=Depends(sesion)):
    return consultar("""
        SELECT id_sede, codigo_sede, nombre, ciudad, tipo_sede, estado
        FROM catalogo.sedes
        ORDER BY nombre, id_sede
    """)


@app.get("/api/catalogo/almacenes")
def listar_almacenes(_=Depends(sesion)):
    return consultar("""
        SELECT a.id_almacen, a.codigo_almacen, a.nombre, a.id_sede,
               s.nombre AS sede, a.tipo_almacen, a.estado
        FROM catalogo.almacenes AS a
        JOIN catalogo.sedes AS s ON s.id_sede = a.id_sede
        ORDER BY s.nombre, a.nombre, a.id_almacen
    """)


@app.get("/api/catalogo/productos")
def listar_productos(_=Depends(sesion)):
    return consultar("""
        SELECT p.id_producto, p.sku, p.nombre, c.nombre AS categoria, p.estado
        FROM catalogo.productos AS p
        LEFT JOIN catalogo.categorias AS c ON c.id_categoria = p.id_categoria
        ORDER BY p.nombre, p.sku
    """)


@app.get("/api/catalogo/categorias")
def listar_categorias(_=Depends(sesion)):
    return consultar("""
        SELECT c.id_categoria, c.nombre, COUNT(p.id_producto) AS referencias
        FROM catalogo.categorias AS c
        LEFT JOIN catalogo.productos AS p ON p.id_categoria = c.id_categoria
        GROUP BY c.id_categoria, c.nombre
        ORDER BY c.nombre, c.id_categoria
    """)


# Proveedores y clientes tienen permisos más específicos que el catálogo básico.
@app.get("/api/catalogo/proveedores")
def listar_proveedores(_=Depends(permitir("ADMINISTRADOR", "RESP_COMPRAS"))):
    return consultar("""
        SELECT id_proveedor, razon_social, ciudad, estado
        FROM catalogo.proveedores
        ORDER BY razon_social, id_proveedor
    """)


@app.get("/api/catalogo/clientes")
def listar_clientes(_=Depends(permitir("ADMINISTRADOR", "VENDEDOR"))):
    return consultar("""
        SELECT id_cliente, nombre_completo, tipo_cliente, estado
        FROM catalogo.clientes
        ORDER BY nombre_completo, id_cliente
    """)


# =========================================================================
# PUBLICAR EN TIENDA: dispara un nuevo despliegue de la tienda (Vercel), que
# regenera el catálogo estático. La URL del disparador es un secreto y vive en
# la variable DEPLOY_HOOK_TIENDA; nunca se devuelve al navegador.
# =========================================================================

@app.post("/api/catalogo/publicar-tienda", status_code=202)
def publicar_tienda(cuenta=Depends(sesion)):
    if cuenta.rol not in (ADMIN, RECURSOS["catalogo"]["productos"].rol):
        raise HTTPException(403, "Tu rol no puede publicar en la tienda.")
    disparador = os.getenv("DEPLOY_HOOK_TIENDA")
    if not disparador:
        raise HTTPException(503, "La publicación en tienda no está configurada.")
    try:
        with urllib.request.urlopen(urllib.request.Request(disparador, method="POST"), timeout=10) as respuesta:
            respuesta.read()
    except (urllib.error.URLError, TimeoutError) as error:
        raise HTTPException(502, "No se pudo solicitar la publicación en la tienda.") from error
    return {"mensaje": "Publicación solicitada. La tienda se actualiza en unos minutos."}


# Siguiente SKU libre en la serie SKU-NNNN (máximo actual + 1). Solo lectura: el
# panel lo sugiere al crear un producto y el usuario puede cambiarlo.
@app.get("/api/catalogo/productos/siguiente-sku")
def siguiente_sku(cuenta=Depends(sesion)):
    if cuenta.rol not in (ADMIN, RECURSOS["catalogo"]["productos"].rol):
        raise HTTPException(403, "Tu rol no puede gestionar productos.")
    filas = consultar("""
        SELECT COALESCE(MAX(CAST(SUBSTRING(sku FROM '^SKU-([0-9]+)$') AS INT)), 0) AS mayor
        FROM catalogo.productos
        WHERE sku ~ '^SKU-[0-9]+$'
    """)
    return {"sku": f"SKU-{int(filas[0]['mayor']) + 1:04d}"}
