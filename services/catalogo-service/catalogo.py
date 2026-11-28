from fastapi import Depends, HTTPException, Query

from comun import BaseDatos, permitir, servicio, sesion

db = BaseDatos(__file__, "db_catalogo")
app = servicio("Catálogo y Terceros", db)
consultar = db.consultar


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
