-- El estado de uso de un cupon se deriva de usado_en/usado_por.
--
-- `usado` era una tercera copia del mismo dato y podia desincronizarse de sus
-- dos columnas fuente. La entidad ahora lo deriva como `usado_en IS NOT NULL`,
-- asi que la columna sobra.
--
-- Idempotente.

ALTER TABLE public.cupones
    DROP COLUMN IF EXISTS usado;

-- Un cupon esta usado si y solo si tiene fecha y usuario de uso.
-- NOT VALID evita validar filas historicas inconsistentes (hoy la tabla esta
-- vacia), pero la regla se aplica a toda fila nueva o modificada.
ALTER TABLE public.cupones
    DROP CONSTRAINT IF EXISTS chk_cupones_uso_consistente;

ALTER TABLE public.cupones
    ADD CONSTRAINT chk_cupones_uso_consistente
    CHECK ((usado_en IS NULL) = (usado_por IS NULL)) NOT VALID;
