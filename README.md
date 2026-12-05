# DistribuRed

DistribuRed reúne catálogo, compras, inventarios, ventas, identidad y reportes de una
empresa comercial con tres sedes de venta y un centro de distribución. Cada servicio
es dueño de su instancia PostgreSQL. La tienda en línea y el panel de gestión son un
proyecto Astro que consume esos servicios.

## Arquitectura

| Componente | Función | Base de datos |
|---|---|---|
| Tienda (Astro) | Catálogo público, carrito, checkout y panel de gestión | — |
| Catálogo y Terceros | Sedes, almacenes, productos, clientes y cobertura por ciudad | `db_catalogo` |
| Inventarios y Transferencias | Existencias, transferencias y reabastecimiento | `db_inventario` |
| Identidad y Accesos | Empleados, usuarios, login y tokens firmados | `db_identidad` |
| Compras y Abastecimiento | Órdenes de compra y recepciones | `db_compras` |
| Ventas y Pagos | Pedidos, pagos, devoluciones y checkout (incluye el pago simulado) | `db_ventas` |
| Reportes Corporativos | Vistas de lectura consolidadas | `db_reportes` |

Las seis bases viven en Neon (PostgreSQL). El pago simulado no tiene base propia: corre
dentro de Ventas y valida el formato de la tarjeta (Luhn, vencimiento y CVV). Aprueba o
rechaza con probabilidad configurable (`PAGO_PROB_APROBACION`, por defecto 0.85).

La pasarela local (`services/pasarela.py`) reparte las llamadas `/api/...` durante el
desarrollo. En producción no se despliega: la tienda reenvía esas rutas con `vercel.json`.

## Estructura del repositorio

```text
services/            Servicios FastAPI (uno por dominio) y pasarela local
sql/                 Esquemas, datos de prueba, permisos, vistas y pruebas SQL
tienda/              Proyecto Astro: tienda del cliente y panel de gestión
scripts/             Utilidades (preparar_vercel.py)
tests/               Pruebas de los servicios Python (no requieren PostgreSQL)
documents/           Manuales de instalación y arquitectura de datos
```

## Arranque local

Requiere Python 3.10 o superior y Node.js. Desde la raíz, con el entorno virtual activo:

```powershell
python -m pip install -r requirements-dev.txt
python configurar_identidad.py claves
python arrancar.py
```

`arrancar.py` levanta la pasarela (puerto 8000) y los servicios (8001 a 8007). En otra
terminal, la tienda:

```powershell
cd tienda
npm ci
npm run dev
```

Abre <http://localhost:4321/> para la tienda y <http://localhost:4321/panel/login> para
el panel. Cada servicio necesita su archivo `.env` con las conexiones a su base; el
[manual de la aplicación](documents/instalacion-app.md) describe los pasos.

## Despliegue en Vercel

Son siete proyectos independientes: la tienda y seis servicios de datos. El pago
simulado va dentro del proyecto de Ventas. La tienda se publica en
<https://distribured.live>.

| Proyecto | Carpeta |
|---|---|
| `distribured-tienda` | `tienda/` |
| `distribured-catalogo` | `services/catalogo-service/` |
| `distribured-inventario` | `services/inventario-service/` |
| `distribured-identidad` | `services/identidad-service/` |
| `distribured-compras` | `services/compras-service/` |
| `distribured-ventas` | `services/ventas-service/` |
| `distribured-reportes` | `services/reportes-service/` |

### Integración y despliegue continuo (CI/CD)

- **Integración (GitHub Actions, `.github/workflows/ci.yml`):** en cada push o pull
  request a `main` corren las pruebas Python, la capa SQL, el build de la tienda y una
  verificación que falla si las copias de los servicios quedaron desactualizadas.
- **Despliegue (integración nativa de Vercel):** cada proyecto está conectado a
  `main` del repositorio. Un push a `main` publica automáticamente los proyectos cuya
  carpeta cambió (cada proyecto tiene un filtro `git diff` que omite los demás).
- Las variables de entorno viven en Vercel, no en el repositorio.

Si alguna vez cambias `services/comun.py` o `services/pago-simulado/pago.py`, regenera
las copias antes de hacer commit:

```powershell
python scripts/preparar_vercel.py
```

### Configuración inicial (ya realizada)

1. Crear cada proyecto y cargar sus variables de entorno en producción. Los valores salen
   de los `.env` locales y de `.claves/`; nunca se suben al repositorio:

   | Variable | Servicios que la usan |
   |---|---|
   | `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_SSLMODE` | Los seis servicios de datos |
   | `JWT_PUBLIC_KEY` | Catálogo, Inventarios, Compras, Ventas, Reportes, Identidad |
   | `JWT_PRIVATE_KEY` | Identidad (firma los tokens) |
   | `SECRETO_INTERNO` | Catálogo, Inventarios, Ventas (mismo valor en los tres) |
   | `URL_CATALOGO`, `URL_INVENTARIO` | Ventas; `URL_CATALOGO` también Compras |
   | `API_BASE`, `PUBLIC_API_BASE` | Tienda: URL del catálogo (generación) y del propio dominio (navegador) |

   Las claves JWT se guardan como texto de una sola línea, con `\n` en lugar de saltos de línea.

2. Vincular cada carpeta al proyecto y conectar el repositorio con `npx vercel git connect`.
   Fijar la carpeta raíz de cada proyecto (por ejemplo `services/catalogo-service` o
   `tienda`) y activar los despliegues desde Git.

3. `tienda/vercel.json` reenvía `/api/<servicio>/...` a cada proyecto y bloquea las rutas
   `/api/<servicio>/interno/...`, que solo usan los servicios entre sí.

Comprobaciones útiles: `GET /salud` de cada servicio, y un login de prueba en
`/api/identidad/login` seguido de una consulta protegida con el token devuelto.

## Centro de distribución

El centro de distribución (sede 4, en Medellín) no vende al cliente. Su inventario sirve
para reabastecer las sedes de venta: cuando una sede no cubre un pedido de la tienda, el
checkout crea una transferencia del almacén del centro al almacén de la sede, marcada
como recibida. Si el pago falla después, esa transferencia y el descuento se compensan.

## La tienda y el panel

- **Tienda (`/`):** catálogo actualizado por solicitud, búsqueda por nombre y presupuesto, carrito, checkout como invitado
  y pantalla de confirmación con el despacho por sede.
- **Panel (`/panel`):** inicio de sesión de empleados y pantallas según el rol
  (inventario con prioridades por unidades faltantes, ventas, compras, transferencias, catálogo, identidad, devoluciones y
  resumen multisede). Los permisos se validan en cada servicio con el token firmado.

## Entrega de Bases de Datos

La entrega SQL utiliza seis instancias PostgreSQL (una por microservicio) y cuatro sedes
dentro de Catálogo, incluyendo el centro de distribución. Las pantallas web y las API son
una extensión del proyecto.

- [Instalación y orden de scripts](documents/instalacion-sql.md)
- [Arquitectura, modelo y permisos](documents/arquitectura-datos.md)
- [Evidencias de las pruebas](documents/evidencias-sql.md)
- [Consultas obligatorias](sql/reportes/20_consultas.sql)

## Pruebas

- Servicios Python: `python -m pytest` (no necesitan PostgreSQL).
- Tienda: `cd tienda && npx astro check && npm run build`.
- Capa SQL: `scripts/verificar_sql.sh` instala la entrega en una instancia PostgreSQL
  vacía y ejecuta `sql/pruebas`. Requiere `PGHOST`, `PGPORT`, `PGUSER`, `PGPASSWORD`
  (superusuario) y `REPORTES_CLAVE`.

GitHub Actions ejecuta las pruebas Python, la capa SQL y el build de la tienda en
`.github/workflows/ci.yml`.

## Pendientes

- Dominio `distribured.live`: publicado y verificado en Vercel.
- Rotar las credenciales de Neon después de la demostración.
- Las contraseñas de demostración que figuraban en versiones anteriores requieren rotación desde Identidad.




### Checkout con sede, vendedor y saldo

La tienda muestra las sedes activas con cobertura para la ciudad. El cliente
elige una sede de venta y un vendedor activo de esa sede. Identidad devuelve
el primer nombre y el identificador comercial interno. El centro de distribución
puede reabastecer a la sede elegida.

- **Total:** la tarjeta de prueba confirma el pago y el pedido si se aprueba.
- **Abono:** guarda el importe confirmado y deja el pedido pendiente por el saldo.
- **Pendiente:** registra el pedido y un pago pendiente por el total. Las
  existencias se descuentan del disponible para reservar la compra.

En el panel de Ventas, usa **Gestionar registros → Pagos** para confirmar un
pago pendiente completo o registrar el saldo de un pedido abonado. El pedido
se confirma al completar el total. Ventas verifica el saldo dentro de la
transacción y conserva sede, almacén, cliente y empleado en el pedido.

Antes de publicar, configura `URL_IDENTIDAD` en Ventas con la URL base directa
de Identidad y `SECRETO_INTERNO` con el mismo valor en Identidad, Ventas,
Catálogo e Inventarios. En local, Ventas usa `http://127.0.0.1:8003` por defecto.
Aplica `sql/permisos/gestion_panel.psql` según el manual, las migraciones
`sql/migraciones/entrega_pedidos.sql` y `sql/migraciones/checkout_solicitudes.sql`
en Ventas y los permisos adicionales
de `sql/permisos/checkout_tienda.psql` con el `DB_USER` de Catálogo y de Ventas.

```text
psql -d db_catalogo -v ON_ERROR_STOP=1 -v servicio=catalogo -v cuenta=USUARIO_API -f sql/permisos/checkout_tienda.psql
psql -d db_ventas -v ON_ERROR_STOP=1 -f sql/migraciones/checkout_solicitudes.sql
psql -d db_ventas -v ON_ERROR_STOP=1 -v servicio=ventas -v cuenta=USUARIO_API -f sql/permisos/checkout_tienda.psql
```

El cobro es simulado. El descuento de inventario y la escritura en Ventas
ocurren en instancias distintas. El flujo intenta compensar existencias ante un
rechazo o error y debe verificarse con cuentas de servicio en el despliegue.

Los reintentos con el mismo identificador recuperan la confirmación almacenada
en Ventas. Los pedidos pendientes reservan stock hasta su liquidación. Esta
versión no libera reservas por vencimiento automáticamente.
