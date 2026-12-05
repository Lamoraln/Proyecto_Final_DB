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
// Última actividad del usuario en esta pestaña (epoch en ms).
const CLAVE_ACTIVIDAD = 'distribured.actividad';
export const MINUTOS_INACTIVIDAD = 15;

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
    if (sesion && sesion.expira * 1000 > Date.now() && !inactiva()) return sesion;
  } catch {
    // Sesión corrupta: se limpia abajo.
  }
  cerrarSesion();
  return null;
}

export function guardarSesion(sesion: Sesion) {
  sessionStorage.setItem(CLAVE, JSON.stringify(sesion));
  registrarActividad();
}

// Marca la actividad actual; vigilarInactividad la usa para cerrar la sesión.
export function registrarActividad() {
  sessionStorage.setItem(CLAVE_ACTIVIDAD, String(Date.now()));
}

function inactiva(): boolean {
  const ultima = Number(sessionStorage.getItem(CLAVE_ACTIVIDAD) ?? 0);
  return ultima > 0 && Date.now() - ultima > MINUTOS_INACTIVIDAD * 60_000;
}

// Cierra la sesión tras MINUTOS_INACTIVIDAD sin actividad y llama a alCerrar.
// Devuelve la función para detener la vigilancia.
export function vigilarInactividad(alCerrar: () => void): () => void {
  registrarActividad();
  let ultimo = 0;
  const alActuar = () => {
    // Escribe como mucho cada 5 s para no saturar sessionStorage.
    const ahora = Date.now();
    if (ahora - ultimo > 5_000) {
      ultimo = ahora;
      registrarActividad();
    }
  };
  const eventos = ['pointerdown', 'keydown', 'scroll', 'touchstart'] as const;
  for (const evento of eventos) window.addEventListener(evento, alActuar, { passive: true });
  const revision = window.setInterval(() => {
    if (sessionStorage.getItem(CLAVE) && inactiva()) {
      cerrarSesion();
      detener();
      alCerrar();
    }
  }, 15_000);
  function detener() {
    window.clearInterval(revision);
    for (const evento of eventos) window.removeEventListener(evento, alActuar);
  }
  return detener;
}

export function sesionActual(): Perfil | null {
  return leerSesion()?.perfil ?? null;
}

export function tokenActual(): string | null {
  return leerSesion()?.token ?? null;
}

export function cerrarSesion() {
  sessionStorage.removeItem(CLAVE);
  sessionStorage.removeItem(CLAVE_ACTIVIDAD);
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
