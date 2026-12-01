-- Pruebas de cobertura de zona (db_catalogo). Deja los datos como estaban.
BEGIN;
DO $pruebas$
DECLARE
    sin_principal text;
    prioridad_repetida text;
    sede_cualquiera integer := (SELECT min(id_sede) FROM catalogo.sedes);
BEGIN
    -- 1. Toda ciudad con cobertura debe tener exactamente una sede de prioridad 1.
    SELECT string_agg(ciudad, ', ') INTO sin_principal
    FROM (
        SELECT ciudad
        FROM catalogo.cobertura_zona
        WHERE estado = 'ACTIVA'
        GROUP BY ciudad, coalesce(zona, '')
        HAVING count(*) FILTER (WHERE prioridad = 1) <> 1
    ) faltantes;
    IF sin_principal IS NOT NULL THEN
        RAISE EXCEPTION 'Ciudades sin una única sede principal: %', sin_principal;
    END IF;
    RAISE NOTICE 'Cada ciudad tiene una sede de prioridad 1.';

    -- 2. No deben existir prioridades repetidas dentro de la misma ciudad/zona.
    SELECT string_agg(ciudad, ', ') INTO prioridad_repetida
    FROM (
        SELECT ciudad
        FROM catalogo.cobertura_zona
        GROUP BY ciudad, coalesce(zona, ''), prioridad
        HAVING count(*) > 1
    ) repetidas;
    IF prioridad_repetida IS NOT NULL THEN
        RAISE EXCEPTION 'Prioridades repetidas en: %', prioridad_repetida;
    END IF;
    RAISE NOTICE 'No hay prioridades repetidas por ciudad.';

    -- 3. La restricción UNIQUE rechaza una prioridad duplicada en una ciudad.
    BEGIN
        INSERT INTO catalogo.cobertura_zona (ciudad, zona, id_sede, prioridad)
        VALUES ('Bogota', NULL, sede_cualquiera, 1);
        RAISE EXCEPTION 'UNIQUE aceptó una prioridad 1 duplicada en Bogota.';
    EXCEPTION WHEN unique_violation THEN
        RAISE NOTICE 'Prioridad duplicada rechazada: %', SQLSTATE;
    END;

    -- 4. La restricción CHECK rechaza una prioridad menor que 1.
    BEGIN
        INSERT INTO catalogo.cobertura_zona (ciudad, zona, id_sede, prioridad)
        VALUES ('CiudadPrueba', NULL, sede_cualquiera, 0);
        RAISE EXCEPTION 'CHECK aceptó una prioridad menor que 1.';
    EXCEPTION WHEN check_violation THEN
        RAISE NOTICE 'Prioridad inválida rechazada: %', SQLSTATE;
    END;

    -- 5. La FK rechaza una sede inexistente.
    BEGIN
        INSERT INTO catalogo.cobertura_zona (ciudad, zona, id_sede, prioridad)
        VALUES ('CiudadPrueba', NULL, (SELECT max(id_sede) + 1 FROM catalogo.sedes), 9);
        RAISE EXCEPTION 'FK aceptó una sede inexistente.';
    EXCEPTION WHEN foreign_key_violation THEN
        RAISE NOTICE 'Sede inexistente rechazada: %', SQLSTATE;
    END;
END
$pruebas$;

-- Demostración: orden de sedes para Bogotá y Medellín.
SELECT ciudad, prioridad, id_sede
FROM catalogo.cobertura_zona
WHERE lower(ciudad) IN ('bogota', 'medellin') AND estado = 'ACTIVA'
ORDER BY ciudad, prioridad;
ROLLBACK;
