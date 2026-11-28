BEGIN;

SET search_path TO catalogo;

-- =========================================================================
-- DATOS DE COBERTURA POR CIUDAD (sintéticos)
-- =========================================================================
-- Sedes reales de la carga: 1 y 2 en Bogotá (VENTA), 3 en Cali (VENTA),
-- 4 en Medellín (DISTRIBUCION). La tienda asigna la sede principal de la
-- ciudad del cliente y usa las demás como respaldo en orden de prioridad.
-- El centro de distribución (sede 4) actúa como respaldo final en todas las
-- ciudades, ya que concentra existencias.

-- Idempotencia: limpiamos antes de insertar los casos de demostración.
DELETE FROM cobertura_zona
 WHERE lower(ciudad) IN ('bogota', 'cali', 'medellin', 'barranquilla');

INSERT INTO cobertura_zona (ciudad, zona, id_sede, prioridad, estado) VALUES
    -- Bogotá: dos sedes locales y el centro de distribución como respaldo.
    ('Bogota', NULL, 1, 1, 'ACTIVA'),
    ('Bogota', NULL, 2, 2, 'ACTIVA'),
    ('Bogota', NULL, 4, 3, 'ACTIVA'),
    -- Cali: sede local y respaldos en Bogotá y distribución.
    ('Cali', NULL, 3, 1, 'ACTIVA'),
    ('Cali', NULL, 4, 2, 'ACTIVA'),
    ('Cali', NULL, 1, 3, 'ACTIVA'),
    -- Medellín: el centro de distribución atiende directo y Bogotá respalda.
    ('Medellin', NULL, 4, 1, 'ACTIVA'),
    ('Medellin', NULL, 1, 2, 'ACTIVA'),
    -- Barranquilla: sin sede propia; se atiende desde distribución y Bogotá.
    ('Barranquilla', NULL, 4, 1, 'ACTIVA'),
    ('Barranquilla', NULL, 1, 2, 'ACTIVA');

COMMIT;
