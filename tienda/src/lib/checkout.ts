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
      <td>${it.nombre}</td>
      <td>${dinero(it.precio)}</td>
      <td>
        <button class="boton secundario" data-menos="${i}">−</button>
        ${it.cantidad}
        <button class="boton secundario" data-mas="${i}">+</button>
      </td>
      <td>${dinero(subtotal)}</td>
      <td><button class="boton secundario" data-quitar="${i}">Quitar</button></td>`;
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
  if (req('numero').replace(/[ -]/g, '').length < 13) return 'El número de tarjeta es muy corto.';
  if (!/^\d{3,4}$/.test(req('cvv'))) return 'El CVV debe tener 3 o 4 dígitos.';
  return null;
}

async function enviar() {
  const mensaje = document.getElementById('mensaje')!;
  const boton = document.getElementById('pagar') as HTMLButtonElement;
  const error = validar();
  if (error) {
    mensaje.innerHTML = `<div class="aviso mal">${error}</div>`;
    return;
  }
  const carrito = leerCarrito();
  const val = (id: string) => (document.getElementById(id) as HTMLInputElement).value;
  const cuerpo = {
    cliente: {
      tipo_documento: 'CC', num_documento: val('documento'),
      nombre_completo: val('nombre'), correo: val('correo'),
    },
    ciudad_entrega: val('ciudad'),
    direccion_entrega: val('direccion'),
    items: carrito.map((i) => ({ id_producto: i.id_producto, cantidad: i.cantidad })),
    tarjeta: {
      numero: val('numero'), nombre: val('tnombre') || val('nombre'),
      mes_exp: Number(val('mes')), anio_exp: Number(val('anio')), cvv: val('cvv'),
    },
  };

  boton.disabled = true;
  mensaje.innerHTML = '<div class="aviso">Procesando pago…</div>';
  try {
    const r = await fetch(`${BASE_NAVEGADOR}/api/ventas/checkout`, {
      method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(cuerpo),
    });
    const datos = await r.json();
    if (!r.ok) {
      mensaje.innerHTML = `<div class="aviso mal">${datos.detail ?? 'No se pudo completar la compra.'}</div>`;
      boton.disabled = false;
      return;
    }
    if (datos.estado === 'CONFIRMADO') {
      // Guarda el resultado para la página de confirmación y vacía el carrito.
      sessionStorage.setItem('ultimo_pedido', JSON.stringify(datos));
      guardarCarrito([]);
      window.location.href = '/confirmacion';
    } else {
      mensaje.innerHTML = `<div class="aviso mal">Pago rechazado: ${datos.motivo ?? ''}. Puedes intentar de nuevo.</div>`;
      boton.disabled = false;
    }
  } catch (e) {
    mensaje.innerHTML = `<div class="aviso mal">Error de red al contactar la pasarela.</div>`;
    boton.disabled = false;
  }
}

export function pagar() {
  pintar();
  document.getElementById('pagar')?.addEventListener('click', enviar);
}
