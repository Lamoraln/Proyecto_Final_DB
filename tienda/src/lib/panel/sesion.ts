// Sesión del panel de gestión. Replica el contrato del frontend anterior:
// la sesión vive en sessionStorage bajo 'distribured.sesion' y caduca por el
// campo `expira` (epoch en segundos). El login lo emite Identidad.
export interface Perfil {
  id: number;
  nombre: string;
  rol: string;
  sedes: number[] | null; // null = todas las sedes (roles globales)
}

export interface Sesion {
  token: string;
  expira: number; // epoch en segundos
  perfil: Perfil;
}

const CLAVE = 'distribured.sesion';

// Páginas del panel permitidas por rol, en orden (la primera es el inicio).
export const paginasPorRol: Record<string, string[]> = {
  ADMINISTRADOR: ['inventario', 'resumen', 'transferencias', 'compras',
                  'ventas', 'catalogo', 'devoluciones', 'identidad'],
  GERENCIA: ['resumen', 'inventario'],
  RESP_INVENTARIO: ['inventario', 'transferencias'],
  RESP_COMPRAS: ['compras'],
  VENDEDOR: ['ventas'],
  AUDITOR: ['resumen'],
};

export function leerSesion(): Sesion | null {
  try {
    const sesion = JSON.parse(sessionStorage.getItem(CLAVE) ?? 'null') as Sesion | null;
    if (sesion && sesion.expira * 1000 > Date.now()) return sesion;
  } catch {
    // Sesión corrupta: se limpia abajo.
  }
  cerrarSesion();
  return null;
}

export function guardarSesion(sesion: Sesion) {
  sessionStorage.setItem(CLAVE, JSON.stringify(sesion));
}

export function sesionActual(): Perfil | null {
  return leerSesion()?.perfil ?? null;
}

export function tokenActual(): string | null {
  return leerSesion()?.token ?? null;
}

export function cerrarSesion() {
  sessionStorage.removeItem(CLAVE);
}

export function permitePantalla(cuenta: Perfil | null, pagina: string): boolean {
  return cuenta ? (paginasPorRol[cuenta.rol]?.includes(pagina) ?? false) : false;
}

export function paginaInicio(cuenta: Perfil | null): string {
  return (cuenta && paginasPorRol[cuenta.rol]?.[0]) ?? 'login';
}

export function permiteSede(cuenta: Perfil | null, sedeId: number | string): boolean {
  return Boolean(cuenta && (cuenta.sedes === null || cuenta.sedes.includes(Number(sedeId))));
}

// Coordinación layout ↔ página sin depender del orden de los scripts.
// El layout llama a `marcarListo(cuenta)` cuando la sesión y el permiso están
// validados; cada página espera `cuandoListo()`. Como es una promesa, funciona
// tanto si la página se suscribe antes como después de que el layout resuelva.
let _resolverListo: (cuenta: Perfil) => void;
const _listo: Promise<Perfil> = new Promise((r) => { _resolverListo = r; });

export function marcarListo(cuenta: Perfil) {
  _resolverListo(cuenta);
}

export function cuandoListo(): Promise<Perfil> {
  return _listo;
}
