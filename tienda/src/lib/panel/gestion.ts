import { consultar, indiceCatalogo } from './api';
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

// Categorías del catálogo (id_categoria → registro), para mostrarlas por nombre.
let categoriasPorId = new Map<any, any>();

function boton(texto: string, accion: () => void) {
  const b = document.createElement('button');
  b.type = 'button';
  b.textContent = texto;
  b.addEventListener('click', accion);
  return b;
}

function control(campo: string, recurso: string, original: Registro | undefined) {
  if (campo === 'id_categoria' && categoriasPorId.size) {
    const s = document.createElement('select');
    s.add(new Option('Seleccionar', ''));
    const categorias = [...categoriasPorId.values()].sort((a, b) => String(a.nombre).localeCompare(String(b.nombre), 'es'));
    for (const categoria of categorias) s.add(new Option(String(categoria.nombre), String(categoria.id_categoria)));
    s.value = String(original?.[campo] ?? '');
    return s;
  }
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


const nombresRecursos: Record<string, string> = {
  producto_proveedor: 'Productos por proveedor',
  inventarios: 'Existencias',
  detalle_transferencia: 'Líneas de transferencia',
  ordenes_compra: 'Órdenes de compra',
  detalle_orden_compra: 'Líneas de compra',
  recepciones_compra: 'Recepciones',
  detalle_recepcion: 'Líneas de recepción',
  pedidos_venta: 'Pedidos',
  detalle_pedido: 'Líneas de pedido',
  detalle_devolucion: 'Líneas de devolución',
  usuarios: 'Cuentas de usuario',
};
const etiquetas: Record<string, string> = {
  id_sede: 'Sede', id_almacen: 'Almacén', id_producto: 'Producto',
  id_categoria: 'Categoría', id_cliente: 'Cliente', id_proveedor: 'Proveedor',
  id_empleado: 'Empleado', id_pedido: 'Pedido', id_orden_compra: 'Orden de compra',
  id_recepcion: 'Recepción', id_transferencia: 'Transferencia',
  contrasena: 'Contraseña', precio_lista: 'Precio de lista', stock_minimo: 'Stock mínimo',
};
const tituloCampo = (campo: string) => etiquetas[campo] ?? rotulo(campo);
const mensajeError = (e: unknown) => e instanceof Error ? e.message : 'La operación falló. Intenta de nuevo.';

function parrafo(clase: string, texto = '') {
  const p = document.createElement('p');
  p.className = clase;
  p.textContent = texto;
  return p;
}

export async function montarGestion(main: HTMLElement, pagina: string, perfil: Perfil) {
  const configuracion = recursosPorPagina[pagina];
  const controles = main.querySelector<HTMLElement>('.modulo-vistas');
  const operacion = main.querySelector<HTMLElement>('.modulo-operacion');
  if (!configuracion || !escritores.includes(perfil.rol) || !controles || !operacion) return;
  const [servicio, nombres] = configuracion;
  const base = `${servicio}/gestion`;
  const panel = document.createElement('section');
  panel.className = 'panel registros';
  panel.hidden = true;
  panel.setAttribute('aria-label', 'Gestión de registros');
  main.insertBefore(panel, operacion);
  const vistaOperativa = boton('Vista operativa', () => {
    if (huboCambios) {
      window.location.reload();
      return;
    }
    cambiarVista(false);
  });
  const vistaRegistros = boton('Gestionar registros', () => cambiarVista(true));
  vistaOperativa.setAttribute('aria-pressed', 'true');
  vistaRegistros.setAttribute('aria-pressed', 'false');
  controles.append(vistaOperativa, vistaRegistros);
  controles.hidden = false;

  let huboCambios = false;
  let preparada = false;
  let preparando = false;

  function cambiarVista(gestion: boolean) {
    operacion!.hidden = gestion;
    panel.hidden = !gestion;
    vistaOperativa.setAttribute('aria-pressed', String(!gestion));
    vistaRegistros.setAttribute('aria-pressed', String(gestion));
    if (gestion && !preparada && !preparando) void preparar();
  }

  async function preparar() {
    preparando = true;
    panel.replaceChildren(parrafo('empty', 'Cargando registros…'));
    try {
      const recursos = await consultar<Record<string, Recurso>>(base, { cache: 'no-store' });
      const selector = document.createElement('select');
      for (const nombre of nombres) {
        if (recursos[nombre]) selector.add(new Option(nombresRecursos[nombre] ?? rotulo(nombre), nombre));
      }
      if (!selector.options.length) {
        panel.replaceChildren(parrafo('empty', 'Tu cuenta no tiene registros editables en este módulo.'));
        preparada = true;
        return;
      }

      const cabecera = document.createElement('div');
      cabecera.className = 'registro-toolbar';
      const titulo = document.createElement('h2');
      const etiqueta = document.createElement('label');
      etiqueta.append('Tipo de registro', selector);
      const buscar = document.createElement('input');
      buscar.type = 'search';
      buscar.placeholder = 'Buscar en esta página';
      buscar.setAttribute('aria-label', 'Buscar en esta página');
      const nuevo = boton('+ Nuevo registro', () => abrirEditor());
      nuevo.className = 'panel-primario';
      cabecera.append(titulo, etiqueta, buscar, nuevo);
      const aviso = parrafo('registro-aviso');
      aviso.setAttribute('role', 'status');
      // Publicar: solo para productos del Catálogo. Vuelve a desplegar la tienda.
      const barraTienda = document.createElement('div');
      barraTienda.className = 'registro-publicar';
      const publicar = boton('Publicar en tienda', () => void publicarEnTienda());
      publicar.className = 'panel-primario';
      const ayudaPublicar = parrafo('registro-ayuda', 'Los productos activos aparecen en la tienda después de publicar.');
      const errorPublicar = parrafo('registro-error');
      errorPublicar.setAttribute('role', 'alert');
      barraTienda.append(publicar, ayudaPublicar, errorPublicar);
      const mostrarPublicar = () => {
        barraTienda.hidden = !(servicio === 'catalogo' && selector.value === 'productos');
      };
      async function publicarEnTienda() {
        errorPublicar.textContent = '';
        publicar.disabled = true;
        try {
          const respuesta = await consultar<{ mensaje: string }>('catalogo/publicar-tienda', { method: 'POST' });
          aviso.textContent = respuesta.mensaje;
          // Evita disparar despliegues seguidos.
          setTimeout(() => { publicar.disabled = false; }, 60_000);
        } catch (e) {
          errorPublicar.textContent = mensajeError(e);
          publicar.disabled = false;
        }
      }
      const listado = document.createElement('div');
      listado.className = 'table-wrap registro-tabla';
      const navegacion = document.createElement('div');
      navegacion.className = 'registro-paginacion';

      const dialogo = document.createElement('dialog');
      dialogo.className = 'panel-dialogo';
      dialogo.setAttribute('aria-labelledby', 'titulo-editor-registro');
      const encabezado = document.createElement('header');
      encabezado.className = 'dialogo-encabezado';
      const tituloEditor = document.createElement('h2');
      tituloEditor.id = 'titulo-editor-registro';
      const cerrar = boton('×', () => dialogo.close());
      cerrar.setAttribute('aria-label', 'Cerrar ventana');
      cerrar.className = 'panel-icono';
      encabezado.append(tituloEditor, cerrar);
      const detalleEditor = parrafo('dialogo-detalle');
      const formulario = document.createElement('form');
      const camposEditor = document.createElement('div');
      camposEditor.className = 'registro-campos';
      const errorEditor = parrafo('registro-error');
      errorEditor.setAttribute('role', 'alert');
      const pie = document.createElement('footer');
      pie.className = 'dialogo-pie';
      const cancelar = boton('Cancelar', () => dialogo.close());
      const guardar = document.createElement('button');
      guardar.type = 'submit';
      pie.append(cancelar, guardar);
      formulario.append(camposEditor, errorEditor, pie);
      dialogo.append(encabezado, detalleEditor, formulario);

      let numero = 1;
      let solicitud = 0;
      let datos: Pagina = { filas: [], siguiente: false };

      function render() {
        const nombre = selector.value;
        const recurso = recursos[nombre];
        const filtro = buscar.value.toLocaleLowerCase('es-CO').trim();
        const filas = datos.filas.filter((r) => Object.values(r).some((v) =>
          String(v ?? '').toLocaleLowerCase('es-CO').includes(filtro)));
        if (!filas.length) {
          listado.replaceChildren(parrafo('empty', filtro ? 'No hay coincidencias en esta página.' : 'Todavía no hay registros.'));
          return;
        }

        const ordenar = (c: string) => c === 'nombre' || c === 'nombre_completo' || c === 'razon_social' ? 0
          : recurso.claves.includes(c) ? 1 : 2;
        const columnas = Object.keys(filas[0]).sort((a, b) => ordenar(a) - ordenar(b));
        const tabla = document.createElement('table');
        const filaCabecera = tabla.createTHead().insertRow();
        for (const texto of [...columnas.map(tituloCampo), 'Acciones']) {
          const th = document.createElement('th');
          th.scope = 'col';
          th.textContent = texto;
          filaCabecera.append(th);
        }
        filaCabecera.lastElementChild!.classList.add('registro-acciones');

        const cuerpo = tabla.createTBody();
        for (const registro of filas) {
          const fila = cuerpo.insertRow();
          for (const campo of columnas) {
            const celda = fila.insertCell();
            const valor = registro[campo];
            if (campo === 'estado' && valor != null) {
              const insignia = document.createElement('span');
              insignia.className = 'badge ' + (/^(ACTIV[OA]|CONFIRMADO|RECIBIDA|APROBADA|COMPLETADO)$/.test(String(valor))
                ? 'disponible' : /^(PENDIENTE|PARCIAL|EN_TRANSITO|SOLICITADA)$/.test(String(valor)) ? 'bajo' : 'ausente');
              insignia.textContent = rotulo(String(valor).toLowerCase());
              celda.append(insignia);
            } else if (campo === 'id_categoria' && categoriasPorId.has(valor)) {
              celda.textContent = categoriasPorId.get(valor).nombre;
            } else {
              celda.textContent = valor === true ? 'Sí' : valor === false ? 'No' : String(valor ?? '—');
            }
          }
          const acciones = fila.insertCell();
          acciones.className = 'registro-acciones';
          const clave = recurso.claves.map((c) => registro[c]).join('-');
          if (registro.canal === 'TIENDA') {
            acciones.textContent = 'Pedido de tienda';
            continue;
          }
          acciones.append(boton('Editar', () => abrirEditor(registro, clave)));
          if (recurso.baja) {
            const eliminar = boton('Eliminar', () => abrirEditor(registro, clave, true));
            eliminar.className = 'panel-eliminar';
            acciones.append(eliminar);
          }
        }
        listado.replaceChildren(tabla);
      }

      async function cargar() {
        const actual = ++solicitud;
        const nombre = selector.value;
        titulo.textContent = nombresRecursos[nombre] ?? rotulo(nombre);
        listado.replaceChildren(parrafo('empty', 'Cargando registros…'));
        listado.setAttribute('aria-busy', 'true');
        navegacion.replaceChildren();
        buscar.disabled = nuevo.disabled = true;
        try {
          const resultado = await consultar<Pagina>(`${base}/${nombre}?pagina=${numero}`, { cache: 'no-store' });
          if (actual !== solicitud) return;
          datos = resultado;
          buscar.disabled = nuevo.disabled = false;
          render();
          const anterior = boton('Anterior', () => { numero--; void cargar(); });
          anterior.disabled = numero <= 1;
          const siguiente = boton('Siguiente', () => { numero++; void cargar(); });
          siguiente.disabled = !datos.siguiente;
          navegacion.append(anterior, document.createTextNode(`Página ${numero}`), siguiente);
        } catch (e) {
          if (actual === solicitud) listado.replaceChildren(parrafo('empty', mensajeError(e)),
            boton('Reintentar', () => void cargar()));
        } finally {
          if (actual === solicitud) listado.removeAttribute('aria-busy');
        }
      }

      function abrirEditor(registro?: Registro, clave?: string, eliminar = false) {
        const nombre = selector.value;
        const recurso = recursos[nombre];
        const campos = eliminar ? [] : (registro ? recurso.edicion : recurso.alta)
          .filter((c) => !(['VENDEDOR', 'RESP_COMPRAS'].includes(perfil.rol) && c === 'id_empleado'));
        const inputs = campos.map((campo) => {
          const input = control(campo, nombre, registro);
          if (!registro && campo === 'id_sede' && perfil.sedes?.length === 1) {
            input.value = String(perfil.sedes[0]);
            (input as HTMLInputElement).readOnly = true;
          }
          const etiqueta = document.createElement('label');
          etiqueta.append(tituloCampo(campo), input);
          return { campo, input, etiqueta, inicial: input.value };
        });
        if (!registro && nombre === 'productos') {
          // Sugiere el siguiente SKU libre; el usuario puede cambiarlo.
          const campoSku = inputs.find((c) => c.campo === 'sku')?.input as HTMLInputElement | undefined;
          if (campoSku && !campoSku.value) {
            consultar<{ sku: string }>('catalogo/productos/siguiente-sku')
              .then((r) => { if (!campoSku.value) campoSku.value = r.sku; })
              .catch(() => { /* sin sugerencia: el usuario escribe el SKU */ });
          }
        }
        const referencia = registro?.nombre ?? registro?.nombre_completo ?? registro?.razon_social ?? clave;
        tituloEditor.textContent = eliminar ? 'Eliminar registro' : registro ? 'Editar registro' : 'Nuevo registro';
        detalleEditor.textContent = eliminar
          ? `Se eliminará el registro ${referencia}. Esta acción es permanente.`
          : [titulo.textContent, referencia].filter(Boolean).join(' · ');
        guardar.textContent = eliminar ? 'Confirmar eliminación' : 'Guardar';
        guardar.className = eliminar ? 'panel-peligro' : 'panel-primario';
        errorEditor.textContent = '';
        camposEditor.replaceChildren(...inputs.map((i) => i.etiqueta));
        camposEditor.hidden = eliminar;
        formulario.onsubmit = async (e) => {
          e.preventDefault();
          if (guardar.disabled) return;
          const cambios = Object.fromEntries(inputs
            .filter(({ input, inicial }) => registro ? input.value !== inicial : input.value !== '')
            .map(({ campo, input }) => [campo, valorCampo(campo, input.value)]));
          if (!eliminar && !Object.keys(cambios).length) {
            errorEditor.textContent = 'Completa o modifica al menos un campo.';
            return;
          }
          guardar.disabled = cerrar.disabled = cancelar.disabled = true;
          errorEditor.textContent = '';
          try {
            await consultar(`${base}/${nombre}${clave ? '/' + clave : ''}`, eliminar ? { method: 'DELETE' } : {
              method: registro ? 'PATCH' : 'POST',
              headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(cambios),
            });
            huboCambios = true;
            dialogo.close();
            aviso.textContent = eliminar ? 'Registro eliminado.' : registro ? 'Cambios guardados.' : 'Registro creado.';
            if (eliminar && datos.filas.length === 1 && numero > 1) numero--;
            if (!registro) numero = 1;
            buscar.value = '';
            await cargar();
          } catch (e) { errorEditor.textContent = mensajeError(e); }
          finally { guardar.disabled = cerrar.disabled = cancelar.disabled = false; }
        };
        dialogo.showModal();
        (eliminar ? cancelar : inputs[0]?.input ?? guardar).focus();
      }

      dialogo.addEventListener('cancel', (e) => { if (guardar.disabled) e.preventDefault(); });
      selector.addEventListener('change', () => {
        numero = 1;
        buscar.value = aviso.textContent = '';
        mostrarPublicar();
        void cargar();
      });
      buscar.addEventListener('input', render);
      if (servicio === 'catalogo') categoriasPorId = await indiceCatalogo<any>('categorias', 'id_categoria');
      panel.replaceChildren(cabecera, barraTienda, aviso, listado, navegacion, dialogo);
      mostrarPublicar();
      preparada = true;
      await cargar();
    } catch (e) {
      const reintentar = boton('Reintentar', () => void preparar());
      panel.replaceChildren(parrafo('empty', mensajeError(e)), reintentar);
    } finally { preparando = false; }
  }
}
