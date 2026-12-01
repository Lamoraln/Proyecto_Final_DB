BEGIN;

SET search_path TO catalogo;

-- =========================================================================
-- DATOS DE COBERTURA POR CIUDAD (sintéticos)
-- =========================================================================
-- Solo las sedes de VENTA atienden pedidos de la tienda: 1 y 2 en Bogotá,
-- 3 en Cali. La sede 4 (Centro de Distribución, Medellín) NO despacha al
-- cliente final; su inventario reabastece a las sedes de venta mediante
-- transferencias durante el checkout. Por eso la cobertura no la incluye.
--
-- Las ciudades sin sede de venta propia (Medellín, Barranquilla) se atienden
-- desde la sede de venta más cercana en orden de prioridad.

DELETE FROM cobertura_zona
 WHERE lower(ciudad) IN ('bogota', 'cali', 'medellin', 'barranquilla');

INSERT INTO cobertura_zona (ciudad, zona, id_sede, prioridad, estado) VALUES
    -- Bogotá: sus dos tiendas; si ambas quedan cortas, el CD reabastece.
    ('Bogota', NULL, 1, 1, 'ACTIVA'),
    ('Bogota', NULL, 2, 2, 'ACTIVA'),
    -- Cali: su tienda; respaldo en Bogotá Norte.
    ('Cali', NULL, 3, 1, 'ACTIVA'),
    ('Cali', NULL, 1, 2, 'ACTIVA'),
    -- Medellín: sin tienda propia; la atiende Bogotá (y el CD reabastece).
    ('Medellin', NULL, 1, 1, 'ACTIVA'),
    ('Medellin', NULL, 2, 2, 'ACTIVA'),
    -- Barranquilla: sin tienda propia; la atiende Bogotá.
    ('Barranquilla', NULL, 1, 1, 'ACTIVA'),
    ('Barranquilla', NULL, 2, 2, 'ACTIVA');

COMMIT;
