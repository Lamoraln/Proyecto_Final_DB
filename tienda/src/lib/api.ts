// Cliente mínimo de la pasarela de DistribuRed.
// En el servidor (prerender, SSR) usa API_BASE; en el navegador, PUBLIC_API_BASE.

const BASE_SERVIDOR = import.meta.env.API_BASE ?? 'http://127.0.0.1:8000';
export const BASE_NAVEGADOR = import.meta.env.PUBLIC_API_BASE ?? 'http://127.0.0.1:8000';

export interface Producto {
  id_producto: number;
  sku: string;
  nombre: string;
  descripcion: string | null;
  marca: string | null;
  unidad_medida: string;
  precio_lista: number;
  id_categoria: number;
  categoria: string | null;
}

export interface Categoria {
  id_categoria: number;
  nombre: string;
  disponibles: number;
}

async function pedir<T>(ruta: string): Promise<T> {
  const r = await fetch(`${BASE_SERVIDOR}/api/${ruta}`);
  if (!r.ok) throw new Error(`La pasarela respondió ${r.status} para ${ruta}`);
  return r.json() as Promise<T>;
}

export const api = {
  productos: (categoria?: number) =>
    pedir<Producto[]>(`catalogo/tienda/productos${categoria ? `?categoria=${categoria}` : ''}`),
  categorias: () => pedir<Categoria[]>('catalogo/tienda/categorias'),
  ciudades: () => pedir<{ ciudad: string }[]>('catalogo/tienda/ciudades'),
};

export function dinero(valor: number): string {
  return new Intl.NumberFormat('es-CO', {
    style: 'currency', currency: 'COP', maximumFractionDigits: 0,
  }).format(valor);
}
