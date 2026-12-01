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
npm install
npm run dev
```

Abre <http://localhost:4321/> para la tienda y <http://localhost:4321/panel/login> para
el panel. Cada servicio necesita su archivo `.env` con las conexiones a su base; el
[manual de la aplicación](documents/instalacion-app.md) describe los pasos.

## Despliegue en Vercel

Son siete proyectos independientes: la tienda y seis servicios de datos. El pago
simulado va dentro del proyecto de Ventas.

| Proyecto | Carpeta |
|---|---|
| `distribured-tienda` | `tienda/` |
| `distribured-catalogo` | `services/catalogo-service/` |
| `distribured-inventario` | `services/inventario-service/` |
| `distribured-identidad` | `services/identidad-service/` |
| `distribured-compras` | `services/compras-service/` |
| `distribured-ventas` | `services/ventas-service/` |
| `distribured-reportes` | `services/reportes-service/` |

Pasos generales:

1. Preparar las carpetas de los servicios (copia de `comun.py`, punto de entrada
   `index.py`, `requirements.txt` completo y `.vercelignore`):

   ```powershell
   python scripts/preparar_vercel.py
   ```

   Ejecuta este script cada vez que cambien `services/comun.py` o `services/pago-simulado/pago.py`.

2. Iniciar sesión en Vercel desde la carpeta de cada proyecto: `npx vercel login`.

3. Para cada servicio, vincular la carpeta al proyecto y cargar sus variables de entorno
   en producción. Los valores salen de los `.env` locales y de `.claves/`; nunca se
   suben al repositorio:

   | Variable | Servicios que la usan |
   |---|---|
   | `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_SSLMODE` | Los seis servicios de datos |
   | `JWT_PUBLIC_KEY` | Catálogo, Inventarios, Compras, Ventas, Reportes |
   | `JWT_PRIVATE_KEY` | Identidad (firma los tokens) |
   | `SECRETO_INTERNO` | Catálogo, Inventarios, Ventas (mismo valor en los tres) |
   | `URL_CATALOGO`, `URL_INVENTARIO` | Ventas; `URL_CATALOGO` también Compras |

   Las claves JWT se guardan como texto de una sola línea, con `\n` en lugar de saltos de línea.

4. Desplegar cada carpeta con `npx vercel deploy --prod --yes`.

5. Configurar la tienda con las variables `API_BASE` (URL del catálogo, para generar las
   páginas) y `PUBLIC_API_BASE` (URL de la propia tienda, para el navegador), y desplegar
   `tienda/`. El archivo `tienda/vercel.json` reenvía `/api/<servicio>/...` a cada proyecto y
   bloquea las rutas `/api/<servicio>/interno/...`, que solo usan los servicios entre sí.

Comprobaciones útiles: `GET /salud` de cada servicio, y un login de prueba en
`/api/identidad/login` seguido de una consulta protegida con el token devuelto.

## Centro de distribución

El centro de distribución (sede 4, en Medellín) no vende al cliente. Su inventario sirve
para reabastecer las sedes de venta: cuando una sede no cubre un pedido de la tienda, el
checkout crea una transferencia del almacén del centro al almacén de la sede, marcada
como recibida. Si el pago falla después, esa transferencia y el descuento se compensan.

## La tienda y el panel

- **Tienda (`/`):** catálogo por categorías, búsqueda, carrito, checkout como invitado
  y pantalla de confirmación con el despacho por sede.
- **Panel (`/panel`):** inicio de sesión de empleados y pantallas según el rol
  (inventario, ventas, compras, transferencias, catálogo, identidad, devoluciones y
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

- Dominio propio para la tienda: falta conectarlo al proyecto `distribured-tienda`.
- Rotar las credenciales de Neon después de la demostración.
- Usuarios de prueba: `usuarios_prueba.txt` contiene contraseñas en texto plano. Conviene
  retirarlo del repositorio.
