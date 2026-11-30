-- Alinea los tipos fisicos con su semantica:
--   * dinero / porcentaje / rating -> numeric con precision explicita
--   * conteos -> integer
--
-- Idempotente: volver a correrla sobre una base ya migrada no tiene efecto.
-- No usa BEGIN/COMMIT: el runner envuelve cada archivo en una transaccion.

-- Guarda: nunca redondear en silencio. Si alguna columna de conteo tuviera
-- valores fraccionarios, abortamos antes de tocar nada.
DO $$
DECLARE
    r record;
    n bigint;
BEGIN
    FOR r IN
        SELECT * FROM (VALUES
            ('productos', 'stock'),
            ('productos', 'stock_minimo'),
            ('carrito_items', 'cantidad'),
            ('detalle_pedidos', 'cantidad'),
            ('resenas', 'estrellas'),
            ('venta_local_items', 'cantidad')
        ) AS v(tabla, columna)
    LOOP
        EXECUTE format(
            'SELECT count(*) FROM public.%I WHERE %I IS NOT NULL AND %I <> trunc(%I)',
            r.tabla, r.columna, r.columna, r.columna
        ) INTO n;
        IF n > 0 THEN
            RAISE EXCEPTION
                'public.%.% tiene % valores fraccionarios; revisar antes de convertir a integer',
                r.tabla, r.columna, n;
        END IF;
    END LOOP;
END $$;

-- Dinero / porcentaje / rating.
ALTER TABLE public.productos
    ALTER COLUMN precio          TYPE numeric(10,2) USING precio::numeric(10,2),
    ALTER COLUMN precio_original TYPE numeric(10,2) USING precio_original::numeric(10,2),
    ALTER COLUMN descuento       TYPE numeric(10,2) USING descuento::numeric(10,2),
    ALTER COLUMN rating          TYPE numeric(3,1)  USING rating::numeric(3,1);

ALTER TABLE public.detalle_pedidos
    ALTER COLUMN precio_unitario TYPE numeric(10,2) USING precio_unitario::numeric(10,2),
    ALTER COLUMN precio_original TYPE numeric(10,2) USING precio_original::numeric(10,2);

ALTER TABLE public.pedidos
    ALTER COLUMN total               TYPE numeric(10,2) USING total::numeric(10,2),
    ALTER COLUMN subtotal            TYPE numeric(10,2) USING subtotal::numeric(10,2),
    ALTER COLUMN descuento_productos TYPE numeric(10,2) USING descuento_productos::numeric(10,2),
    ALTER COLUMN descuento_cupon     TYPE numeric(10,2) USING descuento_cupon::numeric(10,2);

ALTER TABLE public.pagos
    ALTER COLUMN monto TYPE numeric(10,2) USING monto::numeric(10,2);

-- Conteos.
ALTER TABLE public.productos
    ALTER COLUMN stock DROP DEFAULT,
    ALTER COLUMN stock TYPE integer USING stock::integer,
    ALTER COLUMN stock SET DEFAULT 0,
    ALTER COLUMN stock_minimo TYPE integer USING stock_minimo::integer;

ALTER TABLE public.carrito_items
    ALTER COLUMN cantidad DROP DEFAULT,
    ALTER COLUMN cantidad TYPE integer USING cantidad::integer,
    ALTER COLUMN cantidad SET DEFAULT 1;

ALTER TABLE public.detalle_pedidos
    ALTER COLUMN cantidad TYPE integer USING cantidad::integer;

ALTER TABLE public.resenas
    ALTER COLUMN estrellas TYPE integer USING estrellas::integer;

ALTER TABLE public.venta_local_items
    ALTER COLUMN cantidad TYPE integer USING cantidad::integer;
