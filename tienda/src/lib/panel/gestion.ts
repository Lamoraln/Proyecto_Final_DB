import { consultar } from './api';
import type { Perfil } from './sesion';

type Registro = Record<string, string | number | boolean | null>;
type Recurso = { claves: string[]; alta: string[]; edicion: string[]; baja: boolean };
type Pagina = { filas: Registro[]; siguiente: boolean };

const recursosPorPagina: Record<string, [string, string[]]> = {
  catalogo: ['catalogo', ['sedes', 'almacenes', 'categorias', 'productos', 'proveedores', 'clientes', 'producto_proveedor']],
  inventario: ['inventarios', ['inventarios']],
  transferencias: ['inventarios', ['transferencias', 'detalle_transferencia']],
  compras: ['compras', ['ordenes_compra', 'detalle_orden_compra', 'recepciones_compra', 'detalle_recepcion']],
  ventas: ['ventas', ['pedidos_venta', 'detalle_pedido', 'pagos']],
  devoluciones: ['ventas', ['devoluciones', 'detalle_devolucion']],
  identidad: ['identidad', ['empleados', 'usuarios']],
};
const escritores = ['ADMINISTRADOR', 'RESP_INVENTARIO', 'RESP_COMPRAS', 'VENDEDOR'];
const estados: Record<string, string[]> = {
  sedes: ['ACTIVA', 'INACTIVA'],
  ordenes_compra: ['PENDIENTE', 'PARCIAL', 'RECIBIDA', 'CANCELADA'],
  recepciones_compra: ['PARCIAL', 'TOTAL'],
  transferencias: ['SOLICITADA', 'EN_TRANSITO', 'RECIBIDA', 'CANCELADA'],
  pedidos_venta: ['PENDIENTE', 'CONFIRMADO', 'COMPLETADO', 'CANCELADO'],
  pagos: ['PENDIENTE', 'CONFIRMADO', 'RECHAZADO'],
  devoluciones: ['SOLICITADA', 'APROBADA', 'RECHAZADA'],
};
const opciones: Record<string, string[]> = {
  tipo_sede: ['VENTA', 'DISTRIBUCION'],
  tipo_almacen: ['PRINCIPAL', 'SECUNDARIO', 'DISTRIBUCION'],
  tipo_cliente: ['NATURAL', 'JURIDICO'],
  medio_pago: ['EFECTIVO', 'TARJETA', 'TRANSFERENCIA', 'OTRO'],
  condicion_producto: ['BUEN_ESTADO', 'DANADO', 'DEFECTUOSO'],
  rol: ['ADMINISTRADOR', 'GERENCIA', 'RESP_INVENTARIO', 'RESP_COMPRAS', 'VENDEDOR', 'AUDITOR'],
  proveedor_preferido: ['true', 'false'],
};
const rotulo = (nombre: string) => nombre.replaceAll('_', ' ').replace(/^./, (c) => c.toUpperCase());

function boton(texto: string, accion: () => void) {
  const b = document.createElement('button');
  b.type = 'button';
  b.textContent = texto;
  b.addEventListener('click', accion);
  return b;
}

function control(campo: string, recurso: string, original: Registro | undefined) {
  const lista = campo === 'estado' ? estados[recurso] ?? ['ACTIVO', 'INACTIVO'] : opciones[campo];
  const actual = original?.[campo];
  if (lista) {
    const s = document.createElement('select');
    s.add(new Option('Seleccionar', ''));
    for (const valor of new Set([...lista, ...(actual == null ? [] : [String(actual)])])) {
      s.add(new Option(rotulo(valor.toLowerCase()), valor));
    }
    s.value = String(actual ?? '');
    return s;
  }

  const i = document.createElement('input');
  if (campo === 'contrasena') {
    i.type = 'password';
    i.autocomplete = 'new-password';
    i.minLength = 8;
    i.maxLength = 256;
  } else if (campo === 'correo') {
    i.type = 'email';
  } else if (/^(id_|cantidad|existencia|stock|plazo|precio|valor|costo|capacidad)/.test(campo)) {
    i.type = 'number';
    i.step = /^(precio|valor|costo|capacidad)/.test(campo) ? '0.01' : '1';
    i.min = campo.startsWith('id_') ? '1' : '0';
  } else if (campo.startsWith('fecha_')) {
    i.type = campo === 'fecha_contratacion' ? 'date' : 'datetime-local';
    i.step = '1';
  }
  i.value = String(actual ?? '');
  return i;
}

function valorCampo(campo: string, valor: string) {
  if (!valor) return null;
  if (campo === 'proveedor_preferido') return valor === 'true';
  if (/^(id_|cantidad|existencia|stock|plazo)/.test(campo)) return Number(valor);
  return valor;
}

export async function montarGestion(main: HTMLElement, pagina: string, perfil: Perfil) {
  const configuracion = recursosPorPagina[pagina];
  if (!configuracion || !escritores.includes(perfil.rol)) return;
  const [servicio, nombres] = configuracion;
  const base = `${servicio}/gestion`;
  const panel = document.createElement('details');
  panel.className = 'panel traslado';
  const titulo = document.createElement('summary');
  titulo.textContent = 'Gestionar registros';
  const contenido = document.createElement('div');
  contenido.style.padding = '0 20px 20px';
  panel.append(titulo, contenido);
  main.append(panel);
  panel.addEventListener('toggle', async () => {
    if (!panel.open || contenido.childNodes.length) return;
    contenido.textContent = 'Cargando permisos…';
    try {
      const recursos = await consultar<Record<string, Recurso>>(base);
      const selector = document.createElement('select');
      for (const nombre of nombres) if (recursos[nombre]) selector.add(new Option(rotulo(nombre), nombre));
      if (!selector.options.length) { panel.remove(); return; }

      const barra = document.createElement('div');
      barra.className = 'filters';
      const etiqueta = document.createElement('label');
      etiqueta.append('Registro', selector);
      const aviso = document.createElement('p');
      aviso.setAttribute('role', 'status');
      const formulario = document.createElement('form');
      formulario.className = 'filters';
      formulario.hidden = true;
      const listado = document.createElement('div');
      listado.className = 'table-wrap';
      const navegacion = document.createElement('div');
      navegacion.className = 'filters';
      let numero = 1;
      let solicitud = 0;

      async function cargar() {
        const actual = ++solicitud;
        const nombre = selector.value;
        const recurso = recursos[nombre];
        listado.textContent = 'Cargando registros…';
        navegacion.replaceChildren();
        try {
          const datos = await consultar<Pagina>(`${base}/${nombre}?pagina=${numero}`);
          if (actual !== solicitud) return;
          const columnas = Object.keys(datos.filas[0] ?? {}).filter((c) => c !== 'contrasena');
          const tabla = document.createElement('table');
          const cabecera = tabla.createTHead().insertRow();
          for (const campo of [...columnas.map(rotulo), 'Acciones']) {
            const th = document.createElement('th');
            th.scope = 'col';
            th.textContent = campo;
            cabecera.append(th);
          }
          const cuerpo = tabla.createTBody();
          for (const registro of datos.filas) {
            const fila = cuerpo.insertRow();
            for (const campo of columnas) fila.insertCell().textContent = String(registro[campo] ?? '—');
            const acciones = fila.insertCell();
            const clave = recurso.claves.map((c) => registro[c]).join('-');
            acciones.append(boton('Editar', () => editar(registro, clave)));
            if (recurso.baja) acciones.append(boton('Eliminar', async () => {
              if (!window.confirm(`¿Eliminar el registro ${clave} de ${rotulo(nombre)}?`)) return;
              try {
                await consultar(`${base}/${nombre}/${clave}`, { method: 'DELETE' });
                aviso.textContent = 'Registro eliminado.';
                if (datos.filas.length === 1 && numero > 1) numero--;
                await cargar();
              } catch (e) { error(e); }
            }));
          }
          if (datos.filas.length) listado.replaceChildren(tabla);
          else listado.textContent = 'No hay registros en esta página.';
          if (numero > 1) navegacion.append(boton('Anterior', () => { numero--; void cargar(); }));
          navegacion.append(document.createTextNode(`Página ${numero}`));
          if (datos.siguiente) navegacion.append(boton('Siguiente', () => { numero++; void cargar(); }));
        } catch (e) {
          if (actual === solicitud) {
            listado.replaceChildren();
            error(e);
          }
        }
      }

      function error(e: unknown) {
        aviso.textContent = e instanceof Error ? e.message : 'La operación falló.';
      }

      function editar(registro?: Registro, clave?: string) {
        const nombre = selector.value;
        const recurso = recursos[nombre];
        const campos = (registro ? recurso.edicion : recurso.alta)
          .filter((c) => !(['VENDEDOR', 'RESP_COMPRAS'].includes(perfil.rol) && c === 'id_empleado'));
        const inputs = campos.map((campo) => {
          const input = control(campo, nombre, registro);
          if (!registro && campo === 'id_sede' && perfil.sedes?.length === 1) {
            input.value = String(perfil.sedes[0]);
            (input as HTMLInputElement).readOnly = true;
          }
          const etiqueta = document.createElement('label');
          etiqueta.append(rotulo(campo), input);
          return { campo, input, etiqueta, inicial: input.value };
        });
        const submit = document.createElement('button');
        submit.textContent = 'Guardar';
        formulario.replaceChildren(...inputs.map((i) => i.etiqueta), submit,
          boton('Cancelar', () => { formulario.hidden = true; }));
        formulario.hidden = false;
        aviso.textContent = clave ? `Editando registro ${clave}` : 'Nuevo registro';
        inputs[0]?.input.focus();
        formulario.onsubmit = async (e) => {
          e.preventDefault();
          const datos = Object.fromEntries(inputs
            .filter(({ input, inicial }) => registro ? input.value !== inicial : input.value !== '')
            .map(({ campo, input }) => [campo, valorCampo(campo, input.value)]));
          if (!Object.keys(datos).length) { aviso.textContent = 'Completa o modifica al menos un campo.'; return; }
          submit.disabled = true;
          try {
            await consultar(`${base}/${nombre}${clave ? '/' + clave : ''}`, {
              method: registro ? 'PATCH' : 'POST',
              headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(datos),
            });
            formulario.hidden = true;
            aviso.textContent = 'Registro guardado. Recarga la página para actualizar el resumen superior.';
            await cargar();
          } catch (e) { error(e); }
          finally { submit.disabled = false; }
        };
      }

      barra.append(etiqueta, boton('Nuevo registro', () => editar()));
      selector.addEventListener('change', () => { numero = 1; formulario.hidden = true; void cargar(); });
      contenido.replaceChildren(barra, aviso, formulario, listado, navegacion);
      await cargar();
    } catch (e) {
      contenido.textContent = e instanceof Error ? e.message : 'La gestión no está disponible.';
    }
  });
}
