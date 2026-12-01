// Nombres visuales de sede, compartidos por la tienda y el panel.
// La base guarda nombres genéricos; aquí los mostramos con su ubicación para
// que se entienda dónde queda cada sede sin tocar catalogo.sedes.
export const NOMBRE_SEDE: Record<number, string> = {
  1: 'Tienda Bogotá Norte',
  2: 'Tienda Bogotá Centro',
  3: 'Tienda Cali',
  4: 'Centro de Distribución Medellín',
};

// Nombre visual por id; si no está mapeada, cae al nombre dado o a "Sede N".
export function nombreSede(id: number, nombreBase?: string | null): string {
  return NOMBRE_SEDE[id] ?? nombreBase ?? `Sede ${id}`;
}
