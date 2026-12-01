import { BASE_NAVEGADOR } from '../api';

const servicios = [
  ['catalogo', 'Catálogo y terceros'],
  ['inventarios', 'Inventarios y transferencias'],
  ['identidad', 'Identidad y accesos'],
  ['compras', 'Compras y abastecimiento'],
  ['ventas', 'Ventas y pagos'],
  ['reportes', 'Reportes corporativos'],
] as const;

type Estado = 'Operativo' | 'Base no disponible' | 'Sin respuesta' | 'Sin confirmar' | 'Comprobando…';

export function montarEstadoServicios(abrir: HTMLButtonElement) {
  const dialogo = document.createElement('dialog');
  dialogo.className = 'panel-dialogo estado-dialogo';
  dialogo.setAttribute('aria-labelledby', 'titulo-estado-servicios');
  dialogo.innerHTML = `
    <header class="dialogo-encabezado">
      <h2 id="titulo-estado-servicios">Estado de servicios</h2>
      <button type="button" class="panel-icono" aria-label="Cerrar ventana">×</button>
    </header>
    <p class="dialogo-detalle">Comprueba la conexión de cada API con su base de datos.</p>
    <ul class="estado-lista"></ul>
    <footer class="dialogo-pie">
      <p role="status" class="estado-resumen"></p>
      <button type="button" class="panel-primario">Actualizar</button>
    </footer>`;
  const lista = dialogo.querySelector('ul')!;
  const resumen = dialogo.querySelector<HTMLElement>('.estado-resumen')!;
  const actualizar = dialogo.querySelector<HTMLButtonElement>('.panel-primario')!;
  const cerrar = dialogo.querySelector<HTMLButtonElement>('.panel-icono')!;
  const filas = servicios.map(([id, nombre]) => {
    const fila = document.createElement('li');
    const titulo = document.createElement('strong');
    titulo.textContent = nombre;
    const estado = document.createElement('span');
    estado.className = 'estado-etiqueta';
    fila.append(titulo, estado);
    lista.append(fila);
    return { id, estado };
  });

  let consulta: AbortController | undefined;

  async function comprobar() {
    consulta?.abort();
    const actual = new AbortController();
    consulta = actual;
    actualizar.disabled = true;
    resumen.textContent = 'Comprobando servicios…';
    for (const { estado } of filas) pintar(estado, 'Comprobando…');

    const resultados = await Promise.all(filas.map(async ({ id, estado }) => {
      const resultado = await consultarSalud(id, actual.signal);
      if (!actual.signal.aborted) pintar(estado, resultado);
      return resultado;
    }));

    if (actual.signal.aborted) return;
    const activos = resultados.filter((r) => r === 'Operativo').length;
    resumen.textContent = `${activos} de ${filas.length} operativos · ${new Date().toLocaleTimeString('es-CO')}`;
    actualizar.disabled = false;
  }

  abrir.addEventListener('click', () => {
    dialogo.showModal();
    void comprobar();
  });
  actualizar.addEventListener('click', () => void comprobar());
  cerrar.addEventListener('click', () => dialogo.close());
  dialogo.addEventListener('close', () => { if (!dialogo.open) consulta?.abort(); });
  document.body.append(dialogo);
  abrir.hidden = false;
}

function pintar(elemento: HTMLElement, estado: Estado) {
  elemento.dataset.estado = estado === 'Operativo' ? 'ok' : estado === 'Comprobando…' ? 'espera' : 'error';
  elemento.textContent = estado;
}

async function consultarSalud(servicio: string, cancelar: AbortSignal): Promise<Estado> {
  const control = new AbortController();
  const abortar = () => control.abort();
  cancelar.addEventListener('abort', abortar, { once: true });
  const limite = window.setTimeout(abortar, 11000);
  try {
    const respuesta = await fetch(`${BASE_NAVEGADOR}/api/${servicio}/estado-servicio`, {
      cache: 'no-store',
      signal: control.signal,
    });
    const datos = await respuesta.json().catch(() => null);
    if (respuesta.ok && datos?.base_disponible === true) return 'Operativo';
    if (respuesta.status === 503 && typeof datos?.detail === 'string') {
      if (datos.detail.startsWith('La base del servicio') || datos.detail.startsWith('Falta configurar la base')) {
        return 'Base no disponible';
      }
      if (datos.detail.startsWith('El servicio ')) return 'Sin respuesta';
    }
    return 'Sin confirmar';
  } catch {
    return 'Sin respuesta';
  } finally {
    window.clearTimeout(limite);
    cancelar.removeEventListener('abort', abortar);
  }
}
