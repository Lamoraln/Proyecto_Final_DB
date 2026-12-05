// Lógica de carrito y checkout del lado del navegador.
// Llama a la pasarela de DistribuRed (/api/ventas/checkout) y, si el pago se
// aprueba, lleva a la página de confirmación con el número de pedido.
import { BASE_NAVEGADOR, dinero } from './api';

interface LineaCarrito {
  id_producto: number;
  nombre: string;
  precio: number;
  cantidad: number;
}

function leerCarrito(): LineaCarrito[] {
  try {
    return JSON.parse(localStorage.getItem('carrito') ?? '[]');
  } catch {
    return [];
  }
}

function guardarCarrito(carrito: LineaCarrito[]) {
  localStorage.setItem('carrito', JSON.stringify(carrito));
  document.dispatchEvent(new CustomEvent('carrito:cambio'));
}

function pintar() {
  const carrito = leerCarrito();
  const vacio = document.getElementById('vacio')!;
  const tabla = document.getElementById('tabla')!;
  const formulario = document.getElementById('formulario')!;
  const lineas = document.getElementById('lineas')!;

  if (carrito.length === 0) {
    vacio.hidden = false;
    tabla.hidden = true;
    formulario.hidden = true;
    return;
  }
  vacio.hidden = true;
  tabla.hidden = false;
  formulario.hidden = false;

  let total = 0;
  lineas.innerHTML = '';
  carrito.forEach((it, i) => {
    const subtotal = it.precio * it.cantidad;
    total += subtotal;
    const fila = document.createElement('tr');
    fila.innerHTML = `
      <td></td>
      <td>${dinero(it.precio)}</td>
      <td>
        <button type="button" class="boton secundario" data-menos="${i}">−</button>
        ${it.cantidad}
        <button type="button" class="boton secundario" data-mas="${i}">+</button>
      </td>
      <td>${dinero(subtotal)}</td>
      <td><button class="boton secundario" data-quitar="${i}">Quitar</button></td>`;
    fila.cells[0].textContent = it.nombre;
    lineas.appendChild(fila);
  });
  document.getElementById('total')!.textContent = dinero(total);

  lineas.querySelectorAll<HTMLButtonElement>('[data-mas]').forEach((b) =>
    (b.onclick = () => { const c = leerCarrito(); c[Number(b.dataset.mas)].cantidad++; guardarCarrito(c); pintar(); }));
  lineas.querySelectorAll<HTMLButtonElement>('[data-menos]').forEach((b) =>
    (b.onclick = () => {
      const c = leerCarrito(); const i = Number(b.dataset.menos);
      if (c[i].cantidad > 1) c[i].cantidad--; else c.splice(i, 1);
      guardarCarrito(c); pintar();
    }));
  lineas.querySelectorAll<HTMLButtonElement>('[data-quitar]').forEach((b) =>
    (b.onclick = () => { const c = leerCarrito(); c.splice(Number(b.dataset.quitar), 1); guardarCarrito(c); pintar(); }));
}

function validar(): string | null {
  const req = (id: string) => (document.getElementById(id) as HTMLInputElement).value.trim();
  if (!req('nombre')) return 'Escribe el nombre completo.';
  if (!req('documento')) return 'Escribe el documento.';
  if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(req('correo'))) return 'Escribe un correo válido.';
  if (!req('direccion')) return 'Escribe la dirección de entrega.';
  if (!valor('sede-venta') || !valor('vendedor')) return 'Selecciona una sede y un vendedor disponibles.';
  if (valor('modalidad') === 'PARCIAL' && !(Number(valor('abono')) > 0)) return 'Indica un abono mayor a cero.';
  if (valor('modalidad') === 'PENDIENTE') return null;
  if (req('numero').replace(/[ -]/g, '').length < 13) return 'El número de tarjeta es muy corto.';
  if (!/^\d{3,4}$/.test(req('cvv'))) return 'El CVV debe tener 3 o 4 dígitos.';
  return null;
}

let intento: { datos: string; id: string } | undefined;

async function enviar() {
  const mensaje = document.getElementById('mensaje')!;
  const boton = document.getElementById('pagar') as HTMLButtonElement;
  const error = validar();
  if (error) {
    mensaje.innerHTML = `<div class="aviso mal">${error}</div>`;
    return;
  }
  const carrito = leerCarrito();
  const val = valor;
  const modalidad = val('modalidad');
  const cuerpo = {
    cliente: {
      tipo_documento: 'CC', num_documento: val('documento'),
      nombre_completo: val('nombre'), correo: val('correo'),
    },
    ciudad_entrega: val('ciudad'),
    direccion_entrega: val('direccion'),
    items: carrito.map((i) => ({ id_producto: i.id_producto, cantidad: i.cantidad })),
    id_sede: Number(val('sede-venta')),
    id_empleado: Number(val('vendedor')),
    modalidad,
    abono: modalidad === 'PARCIAL' ? val('abono') : null,
    tarjeta: modalidad === 'PENDIENTE' ? null : {
      numero: val('numero').replace(/[ -]/g, ''), nombre: val('tnombre') || val('nombre'),
      mes_exp: Number(val('mes')), anio_exp: Number(val('anio')), cvv: val('cvv'),
    },
  };

  const datosIntento = JSON.stringify({ ...cuerpo, tarjeta: undefined });
  if (intento?.datos !== datosIntento) intento = { datos: datosIntento, id: crypto.randomUUID() };

  boton.disabled = true;
  mensaje.innerHTML = '<div class="aviso">Procesando pago…</div>';
  try {
    const r = await fetch(`${BASE_NAVEGADOR}/api/ventas/checkout`, {
      method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ ...cuerpo, solicitud: intento.id }),
    });
    const datos = await r.json();
    if (!r.ok) {
      mensaje.textContent = typeof datos.detail === 'string' ? datos.detail :
        (datos.detail?.[0]?.msg ?? 'No se pudo completar la compra.');
      boton.disabled = false;
      return;
    }
    if (datos.estado === 'CONFIRMADO' || datos.estado === 'PENDIENTE') {
      // Guarda el resultado para la página de confirmación y vacía el carrito.
      sessionStorage.setItem('ultimo_pedido', JSON.stringify(datos));
      intento = undefined;
      guardarCarrito([]);
      window.location.href = '/confirmacion';
    } else {
      mensaje.textContent = `Pago rechazado. ${datos.motivo ?? ""}`;
      boton.disabled = false;
    }
  } catch (e) {
    mensaje.innerHTML = `<div class="aviso mal">Error de red al contactar la pasarela.</div>`;
    boton.disabled = false;
  }
}

function valor(id: string) {
  return (document.getElementById(id) as HTMLInputElement | HTMLSelectElement).value;
}

async function cargarOpciones(vendedores = false) {
  const sede = document.querySelector<HTMLSelectElement>('#sede-venta')!;
  const empleado = document.querySelector<HTMLSelectElement>('#vendedor')!;
  const ciudad = valor('ciudad');
  const sedeElegida = sede.value;
  const destino = vendedores ? empleado : sede;
  if (!vendedores) sede.replaceChildren(new Option('Selecciona una sede', ''));
  empleado.replaceChildren(new Option('Selecciona un vendedor', ''));
  if (!ciudad || (vendedores && !sedeElegida)) return;
  const params = new URLSearchParams({ ciudad });
  if (vendedores) params.set('id_sede', sedeElegida);
  const vigente = () => valor('ciudad') === ciudad && (!vendedores || sede.value === sedeElegida);
  try {
    const r = await fetch(`${BASE_NAVEGADOR}/api/ventas/checkout/opciones?${params}`);
    if (!r.ok) throw new Error();
    const datos = await r.json();
    if (!vigente()) return;
    if (vendedores) {
      for (const v of datos.vendedores) empleado.add(new Option(`${v.nombre} · #${v.id_empleado}`, v.id_empleado));
    } else {
      for (const s of datos.sedes) sede.add(new Option(s.sede, s.id_sede));
    }
  } catch {
    if (vigente()) destino.replaceChildren(new Option('Opciones no disponibles. Vuelve a seleccionar.', ''));
  }
}

export function pagar() {
  pintar();
  document.getElementById('ciudad')?.addEventListener('change', () => cargarOpciones());
  document.getElementById('sede-venta')?.addEventListener('change', () => cargarOpciones(true));
  const modalidad = document.getElementById('modalidad')!;
  modalidad.addEventListener('change', () => {
    document.getElementById('campo-abono')!.hidden = valor('modalidad') !== 'PARCIAL';
    document.getElementById('tarjeta')!.hidden = valor('modalidad') === 'PENDIENTE';
  });
  void cargarOpciones();
  document.getElementById('pagar')?.addEventListener('click', enviar);
}
