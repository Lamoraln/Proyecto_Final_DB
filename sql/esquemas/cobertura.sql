BEGIN;

-- Trabajamos dentro del esquema existente de Catálogo.
SET search_path TO catalogo;

-- =========================================================================
-- COBERTURA DE ZONA (Tienda en línea - asignación de sede por ciudad)
-- =========================================================================
-- Cada ciudad del cliente se asocia a una o varias sedes en un orden de
-- preferencia. La sede con prioridad 1 es la principal para esa ciudad; las
-- demás son respaldo cuando la principal no tiene existencias suficientes.
-- Esta tabla es un maestro de Catálogo: no altera las tablas particionadas
-- de Inventarios ni de Ventas.
CREATE TABLE IF NOT EXISTS cobertura_zona (
    id_cobertura SERIAL PRIMARY KEY,
    ciudad       VARCHAR(50) NOT NULL,                 -- Ciudad declarada por el cliente
    zona         VARCHAR(50),                          -- Subzona opcional (barrio, localidad)
    id_sede      INT NOT NULL REFERENCES sedes(id_sede) -- FK local a la sede que atiende
                 ON UPDATE CASCADE ON DELETE RESTRICT,
    prioridad    INT NOT NULL CHECK (prioridad >= 1),  -- 1 = sede principal de la ciudad/zona
    estado       VARCHAR(20) NOT NULL DEFAULT 'ACTIVA'
                 CHECK (estado IN ('ACTIVA', 'INACTIVA')),
    -- Una ciudad/zona no puede repetir la misma sede ni el mismo nivel de prioridad.
    -- NULLS NOT DISTINCT trata las filas sin zona como una misma zona, de modo
    -- que la unicidad aplica aun cuando 'zona' es NULL (cobertura de ciudad entera).
    CONSTRAINT uq_cobertura_sede     UNIQUE NULLS NOT DISTINCT (ciudad, zona, id_sede),
    CONSTRAINT uq_cobertura_prioridad UNIQUE NULLS NOT DISTINCT (ciudad, zona, prioridad)
);

-- Búsqueda típica de la tienda: dado el nombre de la ciudad, en orden de prioridad.
CREATE INDEX IF NOT EXISTS idx_cobertura_ciudad
    ON cobertura_zona (lower(ciudad), prioridad);

COMMIT;
