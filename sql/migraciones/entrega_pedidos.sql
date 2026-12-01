BEGIN;

-- Trabajamos dentro del esquema de Ventas.
SET search_path TO ventas;

-- =========================================================================
-- DIRECCIÓN DE ENTREGA EN PEDIDOS (Tienda en línea)
-- =========================================================================
-- La tienda registra a qué dirección y ciudad se despacha cada pedido. El
-- ADD COLUMN sobre la tabla particionada se propaga a las cuatro particiones
-- por sede sin reescribir datos. Las columnas son opcionales para no invalidar
-- los pedidos internos ya cargados; la tienda siempre las completa.
ALTER TABLE pedidos_venta
    ADD COLUMN IF NOT EXISTS direccion_entrega VARCHAR(150),
    ADD COLUMN IF NOT EXISTS ciudad_entrega    VARCHAR(50);

-- Canal del pedido: 'INTERNO' para la operación del panel, 'TIENDA' para la web.
-- Permite distinguir y auditar los pedidos originados por el cliente final.
ALTER TABLE pedidos_venta
    ADD COLUMN IF NOT EXISTS canal VARCHAR(20) NOT NULL DEFAULT 'INTERNO';

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'chk_pedido_canal'
    ) THEN
        ALTER TABLE pedidos_venta
            ADD CONSTRAINT chk_pedido_canal CHECK (canal IN ('INTERNO', 'TIENDA'));
    END IF;
END$$;

COMMIT;
