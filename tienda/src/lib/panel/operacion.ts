// Listados de operación (ventas, compras, transferencias) para el panel,
// portados del frontend anterior. Cada función traduce IDs a nombres con los
// índices de Catálogo y normaliza la forma que consumen las páginas.
import { consultar, indiceCatalogo } from './api';

export async function listarPedidosVenta() {
  const [pedidos, productos, clientes] = await Promise.all([
    consultar<any[]>('ventas/pedidos'),
    indiceCatalogo<any>('productos', 'id_producto'),
    indiceCatalogo<any>('clientes', 'id_cliente'),
  ]);
  return pedidos.map((p) => ({
    codigo: 'PV-' + p.id_pedido,
    sedeId: p.id_sede as number,
    cliente: clientes.get(p.id_cliente)?.nombre_completo ?? `Cliente #${p.id_cliente}`,
    fecha: p.fecha_pedido as string,
    estado: p.estado as string,
    total: Number(p.total_registrado),
    lineas: (p.lineas as any[]).map((l) => ({
      ...l,
      producto: productos.get(l.id_producto)?.nombre ?? `Producto #${l.id_producto}`,
      sku: productos.get(l.id_producto)?.sku ?? String(l.id_producto),
    })),
    pagos: p.pagos as any[],
  }));
}

export async function listarOrdenesCompra() {
  const [ordenes, productos, almacenes, proveedores] = await Promise.all([
    consultar<any[]>('compras/ordenes'),
    indiceCatalogo<any>('productos', 'id_producto'),
    indiceCatalogo<any>('almacenes', 'id_almacen'),
    indiceCatalogo<any>('proveedores', 'id_proveedor'),
  ]);
  const prod = (linea: any) => ({
    ...linea,
    sku: productos.get(linea.id_producto)?.sku ?? String(linea.id_producto),
    producto: productos.get(linea.id_producto)?.nombre ?? `Producto #${linea.id_producto}`,
  });
  return ordenes.map((orden) => ({
    codigo: 'OC-' + orden.id_orden_compra,
    proveedor: proveedores.get(orden.id_proveedor)?.razon_social ?? `Proveedor #${orden.id_proveedor}`,
    sedeId: almacenes.get(orden.id_almacen_destino)?.id_sede as number | undefined,
    almacen: almacenes.get(orden.id_almacen_destino)?.nombre ?? `Almacén #${orden.id_almacen_destino}`,
    fechaEstimada: orden.fecha_estimada as string | null,
    estado: orden.estado as string,
    lineas: (orden.lineas as any[]).map(prod),
    recepciones: (orden.recepciones as any[]).map((r) => ({ ...r, lineas: (r.lineas as any[]).map(prod) })),
  }));
}

export async function listarTransferencias() {
  const [traslados, productos, almacenes] = await Promise.all([
    consultar<any[]>('inventarios/transferencias'),
    indiceCatalogo<any>('productos', 'id_producto'),
    indiceCatalogo<any>('almacenes', 'id_almacen'),
  ]);
  const nombreAlmacen = (id: number) => {
    const a = almacenes.get(id);
    return a ? `${a.sede} · ${a.nombre}` : `Almacén #${id}`;
  };
  return traslados.map((t) => ({
    codigo: 'TR-' + t.id_transferencia,
    origen: nombreAlmacen(t.id_almacen_origen),
    destino: almacenes.get(t.id_almacen_destino)?.id_sede as number | undefined,
    almacenDestino: nombreAlmacen(t.id_almacen_destino),
    despacho: t.fecha_despacho as string | null,
    recepcion: t.fecha_recepcion as string | null,
    estado: t.estado as string,
    productos: (t.productos as any[]).map((p) => ({
      ...p,
      sku: productos.get(p.id_producto)?.sku ?? String(p.id_producto),
      nombre: productos.get(p.id_producto)?.nombre ?? `Producto #${p.id_producto}`,
    })),
  }));
}

export function fecha(f: string | null): string {
  return f ? f.split('T')[0].split('-').reverse().join('/') : '—';
}

export function badgeEstado(estado: string): string {
  const mapa: Record<string, string> = {
    PENDIENTE: 'bajo', PARCIAL: 'bajo', CONFIRMADO: 'disponible', COMPLETADO: 'disponible',
    RECIBIDA: 'disponible', SOLICITADA: 'bajo', EN_TRANSITO: 'bajo',
    CANCELADO: 'ausente', CANCELADA: 'ausente', RECHAZADO: 'agotado',
  };
  return `<span class="badge ${mapa[estado] ?? 'ausente'}">${estado}</span>`;
}
