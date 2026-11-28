# DistribuRed

DistribuRed reúne catálogo, compras, inventarios, ventas, identidad y reportes.
Cada servicio se ejecuta en un proceso propio y consulta su instancia PostgreSQL.
Una pasarela local reparte las llamadas a las siete API (seis servicios más el
pago simulado). La web —tienda del cliente y panel de gestión— es un proyecto
Astro independiente en `tienda/` que consume la pasarela.

## Arranque de la aplicación

Requiere Python 3.10 o superior y una base configurada por servicio. El
[manual de la aplicación](documents/instalacion-app.md) describe la configuración
inicial, las cuentas PostgreSQL y cómo establecer una contraseña web.

En Windows, con el entorno virtual activo, ejecuta desde la raíz:

```powershell
python -m pip install -r requirements.txt
python configurar_identidad.py claves
python arrancar.py
```

Esto levanta la pasarela y las siete API. En otra terminal, levanta la web Astro:

```powershell
cd tienda
npm install
npm run dev
```

Abre <http://localhost:4321/> para la tienda del cliente y
<http://localhost:4321/panel/login> para el panel de gestión. También puedes
arrancar un solo servicio, por ejemplo `python arrancar.py inventarios`.

## La tienda y el panel

- **Tienda del cliente** (`/`): catálogo público, carrito, checkout como invitado
  y pago simulado. El inventario se descuenta de la sede más cercana por cobertura
  de ciudad, con reparto entre sedes y compensación si el pago falla.
- **Panel de gestión** (`/panel`): inicio de sesión de empleados y las pantallas
  por rol (inventario, ventas, compras, transferencias, catálogo, identidad,
  devoluciones y resumen multisede).

El pago simulado valida el formato de la tarjeta (Luhn, vencimiento y CVV) y
aprueba o rechaza al azar con una probabilidad configurable
(`PAGO_PROB_APROBACION`, por defecto 0.85).

## Entrega de Bases de Datos

La entrega SQL utiliza seis instancias PostgreSQL (una por microservicio) y cuatro sedes
dentro de Catálogo, incluyendo el centro de distribución. El enunciado requiere
implementar y verificar la capa de datos. Las pantallas web y las API locales son
una extensión del proyecto.

- [Instalación y orden de scripts](documents/instalacion-sql.md)
- [Arquitectura, modelo y permisos](documents/arquitectura-datos.md)
- [Evidencias de las pruebas](documents/evidencias-sql.md)
- [Consultas obligatorias](sql/reportes/20_consultas.sql)

## Pruebas

- Servicios Python: `python -m pip install -r requirements-dev.txt` y después
  `python -m pytest`. No necesitan PostgreSQL.
- Capa SQL: `scripts/verificar_sql.sh` instala la entrega en una instancia
  PostgreSQL vacía y ejecuta `sql/pruebas`. Requiere las variables `PGHOST`,
  `PGPORT`, `PGUSER`, `PGPASSWORD` (superusuario) y `REPORTES_CLAVE`. La instancia
  debe aceptar SSL y autenticación scram-sha-256 por TCP, porque el FDW de Reportes
  lo exige.

GitHub Actions ejecuta ambas partes en `.github/workflows/ci.yml`.
