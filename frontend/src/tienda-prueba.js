// Página de prueba del checkout público. Consume la pasarela en el mismo origen.
const carrito = new Map(); // id_producto -> { nombre, precio, cantidad }

async function api(ruta, opciones) {
  const r = await fetch(`/api/${ruta}`, opciones);
  const cuerpo = await r.json().catch(() => ({}));
  if (!r.ok) throw Object.assign(new Error(cuerpo.detail || r.statusText), { status: r.status, cuerpo });
  return cuerpo;
}

function dinero(v) { return new Intl.NumberFormat('es-CO', { style: 'currency', currency: 'COP', maximumFractionDigits: 0 }).format(v); }

function pintarCarrito() {
  const cont = document.getElementById('carrito');
  if (carrito.size === 0) { cont.textContent = 'Vacío'; return; }
  let total = 0;
  const filas = [...carrito.entries()].map(([id, it]) => {
    total += it.precio * it.cantidad;
    return `<div>${it.nombre} × ${it.cantidad} — ${dinero(it.precio * it.cantidad)}
      <button class="sec" data-quitar="${id}">−</button></div>`;
  });
  cont.innerHTML = filas.join('') + `<p><strong>Total: ${dinero(total)}</strong></p>`;
  cont.querySelectorAll('[data-quitar]').forEach(b => b.onclick = () => {
    const id = Number(b.dataset.quitar); const it = carrito.get(id);
    if (it.cantidad > 1) it.cantidad--; else carrito.delete(id);
    pintarCarrito();
  });
}

async function cargarCatalogo() {
  const [productos, ciudades] = await Promise.all([
    api('catalogo/tienda/productos'),
    api('catalogo/tienda/ciudades'),
  ]);
  const sel = document.getElementById('ciudad');
  sel.innerHTML = ciudades.map(c => `<option>${c.ciudad}</option>`).join('');
  const cont = document.getElementById('catalogo');
  cont.innerHTML = productos.slice(0, 12).map(p => `
    <div class="producto">
      <h3>${p.nombre}</h3>
      <div class="precio">${dinero(p.precio_lista)}</div>
      <small>${p.categoria ?? ''}</small>
      <p><button data-add='${JSON.stringify({ id: p.id_producto, nombre: p.nombre, precio: p.precio_lista })}'>Agregar</button></p>
    </div>`).join('');
  cont.querySelectorAll('[data-add]').forEach(b => b.onclick = () => {
    const { id, nombre, precio } = JSON.parse(b.dataset.add);
    const it = carrito.get(id) || { nombre, precio, cantidad: 0 };
    it.cantidad++; carrito.set(id, it); pintarCarrito();
  });
}

async function pagar() {
  const estado = document.getElementById('estado');
  const salida = document.getElementById('salida');
  if (carrito.size === 0) { estado.innerHTML = '<span class="mal">El carrito está vacío.</span>'; return; }
  const cuerpo = {
    cliente: {
      tipo_documento: 'CC', num_documento: document.getElementById('documento').value,
      nombre_completo: document.getElementById('nombre').value,
      correo: document.getElementById('correo').value,
    },
    ciudad_entrega: document.getElementById('ciudad').value,
    direccion_entrega: document.getElementById('direccion').value,
    items: [...carrito.entries()].map(([id, it]) => ({ id_producto: id, cantidad: it.cantidad })),
    tarjeta: {
      numero: document.getElementById('numero').value,
      nombre: document.getElementById('tnombre').value,
      mes_exp: Number(document.getElementById('mes').value),
      anio_exp: Number(document.getElementById('anio').value),
      cvv: document.getElementById('cvv').value,
    },
  };
  estado.textContent = 'Procesando pago…';
  try {
    const r = await api('ventas/checkout', {
      method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(cuerpo),
    });
    if (r.estado === 'CONFIRMADO') {
      estado.innerHTML = `<span class="ok">Pago aprobado · ${r.marca} ****${r.ultimos4} · ` +
        `${r.pedidos.length} pedido(s)</span>`;
      carrito.clear(); pintarCarrito();
    } else {
      estado.innerHTML = `<span class="mal">Pago rechazado: ${r.motivo ?? ''}</span>`;
    }
    salida.textContent = JSON.stringify(r, null, 2);
  } catch (e) {
    estado.innerHTML = `<span class="mal">Error ${e.status ?? ''}: ${e.message}</span>`;
    salida.textContent = JSON.stringify(e.cuerpo ?? {}, null, 2);
  }
}

document.getElementById('pagar').onclick = pagar;
cargarCatalogo().catch(e => { document.getElementById('catalogo').textContent = 'Error al cargar: ' + e.message; });
