// Capa de acceso a la pasarela para el panel de gestión. Adjunta el token de
// sesión como Bearer y, ante un 401, cierra sesión y vuelve al login.
import { BASE_NAVEGADOR } from '../api';
import { cerrarSesion, tokenActual } from './sesion';

export async function consultar<T = any>(ruta: string, opciones: RequestInit = {}): Promise<T> {
  const token = tokenActual();
  const respuesta = await fetch(`${BASE_NAVEGADOR}/api/${ruta}`, {
    ...opciones,
    headers: {
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(opciones.headers ?? {}),
    },
  });

  if (respuesta.status === 401 && token && ruta !== 'identidad/login') {
    cerrarSesion();
    window.location.replace('/panel/login');
  }

  const datos = await respuesta.json().catch(() => ({}));
  if (!respuesta.ok) {
    const detalle = typeof (datos as any).detail === 'string'
      ? (datos as any).detail : `Error HTTP ${respuesta.status}`;
    throw new Error(detalle);
  }
  return datos as T;
}

// Índice de un recurso de catálogo por una clave; Map vacío si Catálogo no responde.
export async function indiceCatalogo<T = any>(recurso: string, clave: string): Promise<Map<any, T>> {
  try {
    const lista = await consultar<T[]>(`catalogo/${recurso}`);
    return new Map(lista.map((item: any) => [item[clave], item]));
  } catch (error) {
    console.warn(`Catálogo no disponible para ${recurso}`, error);
    return new Map();
  }
}

// Widget de directorio: tabla con selector de vista y buscador. Replica
// directorio.js del frontend anterior. `vistas` = [{ titulo, columnas, filas }].
export interface Vista {
  titulo: string;
  columnas: string[];
  filas: (string | number | null)[][];
}

export function montarDirectorio(contenedor: HTMLElement, vistas: Vista[], etiqueta = 'Consulta') {
  const filtros = document.createElement('div');
  filtros.className = 'filters';

  const selector = document.createElement('select');
  const labVista = document.createElement('label');
  labVista.append(etiqueta, selector);
  vistas.forEach((v, i) => selector.add(new Option(v.titulo, String(i))));

  const buscar = document.createElement('input');
  buscar.type = 'search';
  buscar.placeholder = 'Escribe para buscar';
  const labBuscar = document.createElement('label');
  labBuscar.className = 'search';
  labBuscar.append('Buscar en la tabla', buscar);
  filtros.append(labVista, labBuscar);

  const conteo = document.createElement('p');
  conteo.className = 'directorio-conteo';
  conteo.setAttribute('role', 'status');

  const envoltura = document.createElement('div');
  envoltura.className = 'table-wrap';
  const tabla = document.createElement('table');
  const thead = tabla.createTHead();
  const tbody = tabla.createTBody();
  envoltura.append(tabla);

  const normalizar = (v: unknown) =>
    String(v ?? '').toLocaleLowerCase('es-CO').normalize('NFD')
      .replace(/\p{Diacritic}/gu, '').trim();

  function render() {
    const vista = vistas[Number(selector.value)];
    const termino = normalizar(buscar.value);
    const filas = vista.filas.filter((f) => normalizar(f.join(' ')).includes(termino));
    conteo.textContent = `${filas.length} de ${vista.filas.length} registros`;

    thead.replaceChildren();
    const cab = thead.insertRow();
    vista.columnas.forEach((n) => {
      const th = document.createElement('th');
      th.scope = 'col';
      th.textContent = n;
      cab.append(th);
    });

    tbody.replaceChildren();
    if (filas.length === 0) {
      const celda = tbody.insertRow().insertCell();
      celda.colSpan = vista.columnas.length;
      celda.className = 'empty';
      celda.textContent = 'No hay registros para esta consulta.';
      return;
    }
    for (const registro of filas) {
      const fila = tbody.insertRow();
      registro.forEach((valor, i) => {
        const celda = document.createElement(i === 0 ? 'th' : 'td');
        if (i === 0) (celda as HTMLTableCellElement).scope = 'row';
        if (typeof valor === 'number') celda.className = 'number';
        celda.textContent = valor === null || valor === undefined ? '—' : String(valor);
        fila.append(celda);
      });
    }
  }

  selector.addEventListener('change', () => { buscar.value = ''; render(); });
  buscar.addEventListener('input', render);
  contenedor.replaceChildren(filtros, conteo, envoltura);
  render();
}

export function mostrarErrorConsulta(contenedor: HTMLElement, error: unknown) {
  console.error('Error al cargar la consulta', error);
  const p = document.createElement('p');
  p.className = 'empty';
  p.setAttribute('role', 'alert');
  p.textContent = 'No se pudo cargar la consulta.';
  contenedor.replaceChildren(p);
}

export function dineroCOP(valor: number): string {
  return new Intl.NumberFormat('es-CO', {
    style: 'currency', currency: 'COP', maximumFractionDigits: 0,
  }).format(valor);
}

export function escaparHtml(valor: unknown): string {
  return String(valor ?? '').replace(/[&<>"']/g, (c) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  })[c]!);
}
