// Lógica de la pantalla de inventario por sede, portada del frontend anterior.
import { consultar, indiceCatalogo } from './api';
import { permiteSede, type Perfil } from './sesion';
import { nombreSede } from '../sedes';

export interface FilaInventario {
  id_sede?: number;
  id_almacen?: number;
  id_producto?: number;
  existencia: number | null;
  minimo: number | null;
  nombre: string;
  sku: string;
  categoria: string;
  almacen: string | null;
  editable?: boolean;
}

export interface Sede { id: number; nombre: string; tipo?: string; }

export function clasificar(fila: { existencia: number | null; minimo: number | null }): string {
  if (fila.existencia === null) return 'ausente';
  if (fila.existencia === 0) return 'agotado';
  if (fila.minimo !== null && fila.existencia < fila.minimo) return 'bajo';
  return 'disponible';
}

export async function cargarSedes(cuenta: Perfil | null): Promise<{ todas: Sede[]; permitidas: Sede[] }> {
  const maestras = await indiceCatalogo<any>('sedes', 'id_sede');
  const ids = maestras.size ? [...maestras.keys()] : cuenta?.sedes ?? [1, 2, 3, 4];
  const todas = ids.sort((a, b) => a - b).map((id) => ({
    id, nombre: nombreSede(id, maestras.get(id)?.nombre), tipo: maestras.get(id)?.tipo_sede,
  }));
  return { todas, permitidas: todas.filter((s) => permiteSede(cuenta, s.id)) };
}

export async function listarInventario(sedeId: number): Promise<FilaInventario[]> {
  const [existencias, productos, almacenes] = await Promise.all([
    consultar<any[]>(`inventarios?sede_id=${encodeURIComponent(sedeId)}`),
    indiceCatalogo<any>('productos', 'id_producto'),
    indiceCatalogo<any>('almacenes', 'id_almacen'),
  ]);
  const registrados = new Set(existencias.map((i) => i.id_producto));
  const filas: FilaInventario[] = existencias.map((r) => {
    const producto = productos.get(r.id_producto);
    return {
      ...r,
      nombre: producto?.nombre ?? `Producto #${r.id_producto}`,
      sku: producto?.sku ?? String(r.id_producto),
      categoria: producto?.categoria ?? '—',
      almacen: almacenes.get(r.id_almacen)?.nombre ?? `Almacén #${r.id_almacen}`,
    };
  });
  for (const p of productos.values()) {
    if (p.estado === 'ACTIVO' && !registrados.has(p.id_producto)) {
      filas.push({ nombre: p.nombre, sku: p.sku, categoria: p.categoria ?? '—',
        almacen: null, existencia: null, minimo: null });
    }
  }
  return filas;
}

export function guardarMinimo(fila: FilaInventario, minimo: number) {
  return consultar(`inventarios/${fila.id_sede}/${fila.id_almacen}/${fila.id_producto}/minimo`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ minimo }),
  });
}
