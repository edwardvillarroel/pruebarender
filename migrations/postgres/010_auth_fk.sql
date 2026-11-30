-- Alinea las tablas de autenticacion con `usuarios.id` (uuid).
--
-- Antes: refresh_tokens.user_id, codigos_respaldo.user_id y logs_seguridad.user_id
-- eran varchar(36), asi que no se podia declarar la FK contra usuarios.id (uuid).
-- Este archivo convierte los tipos, limpia huerfanos y recien ahi crea las FK.
--
-- Idempotente y defensivo: si algun user_id no es un UUID valido, aborta entero
-- en vez de convertir basura.

-- 1. Convertir tipos (solo si todavia son texto) ---------------------------

DO $$
DECLARE
    tipo text;
    malos bigint;
BEGIN
    SELECT data_type INTO tipo
      FROM information_schema.columns
     WHERE table_schema = 'public'
       AND table_name = 'refresh_tokens'
       AND column_name = 'user_id';

    IF tipo IS NULL THEN
        RAISE EXCEPTION 'No existe refresh_tokens.user_id';
    END IF;

    IF tipo <> 'uuid' THEN
        EXECUTE $sql$
            SELECT count(*) FROM refresh_tokens
             WHERE user_id IS NOT NULL
               AND user_id !~* '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
        $sql$ INTO malos;
        IF malos > 0 THEN
            RAISE EXCEPTION 'refresh_tokens.user_id tiene % valores que no son UUID', malos;
        END IF;
        ALTER TABLE refresh_tokens ALTER COLUMN user_id TYPE uuid USING user_id::uuid;
    END IF;
END
$$;

DO $$
DECLARE
    tipo text;
    malos bigint;
BEGIN
    SELECT data_type INTO tipo
      FROM information_schema.columns
     WHERE table_schema = 'public'
       AND table_name = 'codigos_respaldo'
       AND column_name = 'user_id';

    IF tipo IS NULL THEN
        RAISE EXCEPTION 'No existe codigos_respaldo.user_id';
    END IF;

    IF tipo <> 'uuid' THEN
        EXECUTE $sql$
            SELECT count(*) FROM codigos_respaldo
             WHERE user_id IS NOT NULL
               AND user_id !~* '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
        $sql$ INTO malos;
        IF malos > 0 THEN
            RAISE EXCEPTION 'codigos_respaldo.user_id tiene % valores que no son UUID', malos;
        END IF;
        ALTER TABLE codigos_respaldo ALTER COLUMN user_id TYPE uuid USING user_id::uuid;
    END IF;
END
$$;

DO $$
DECLARE
    tipo text;
    malos bigint;
BEGIN
    SELECT data_type INTO tipo
      FROM information_schema.columns
     WHERE table_schema = 'public'
       AND table_name = 'logs_seguridad'
       AND column_name = 'user_id';

    IF tipo IS NULL THEN
        RAISE EXCEPTION 'No existe logs_seguridad.user_id';
    END IF;

    IF tipo <> 'uuid' THEN
        EXECUTE $sql$
            SELECT count(*) FROM logs_seguridad
             WHERE user_id IS NOT NULL
               AND user_id !~* '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
        $sql$ INTO malos;
        IF malos > 0 THEN
            RAISE EXCEPTION 'logs_seguridad.user_id tiene % valores que no son UUID', malos;
        END IF;
        ALTER TABLE logs_seguridad ALTER COLUMN user_id TYPE uuid USING user_id::uuid;
    END IF;
END
$$;

-- 2. Limpiar referencias huerfanas -----------------------------------------
-- Los tokens y codigos de respaldo son efimeros: si el usuario ya no existe,
-- no tiene sentido conservarlos. La auditoria es historica: se conserva la fila
-- y se suelta el user_id.

DELETE FROM refresh_tokens t
 WHERE NOT EXISTS (SELECT 1 FROM usuarios u WHERE u.id = t.user_id);

DELETE FROM codigos_respaldo c
 WHERE NOT EXISTS (SELECT 1 FROM usuarios u WHERE u.id = c.user_id);

UPDATE logs_seguridad s
   SET user_id = NULL
 WHERE s.user_id IS NOT NULL
   AND NOT EXISTS (SELECT 1 FROM usuarios u WHERE u.id = s.user_id);

-- 3. Crear las FK ----------------------------------------------------------

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
         WHERE conname = 'fk_refresh_tokens_usuario'
           AND conrelid = 'refresh_tokens'::regclass
    ) THEN
        ALTER TABLE refresh_tokens
            ADD CONSTRAINT fk_refresh_tokens_usuario
            FOREIGN KEY (user_id) REFERENCES usuarios (id) ON DELETE CASCADE;
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
         WHERE conname = 'fk_codigos_respaldo_usuario'
           AND conrelid = 'codigos_respaldo'::regclass
    ) THEN
        ALTER TABLE codigos_respaldo
            ADD CONSTRAINT fk_codigos_respaldo_usuario
            FOREIGN KEY (user_id) REFERENCES usuarios (id) ON DELETE CASCADE;
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
         WHERE conname = 'fk_logs_seguridad_usuario'
           AND conrelid = 'logs_seguridad'::regclass
    ) THEN
        ALTER TABLE logs_seguridad
            ADD CONSTRAINT fk_logs_seguridad_usuario
            FOREIGN KEY (user_id) REFERENCES usuarios (id) ON DELETE SET NULL;
    END IF;
END
$$;

-- 4. Indices para las FK ---------------------------------------------------
-- PostgreSQL no indexa las columnas de una FK. `revocar_tokens_de_usuario`
-- filtra por user_id, asi que sin esto cada logout hace un seq scan.

CREATE INDEX IF NOT EXISTS ix_refresh_tokens_user_id ON refresh_tokens (user_id);
CREATE INDEX IF NOT EXISTS ix_codigos_respaldo_user_id ON codigos_respaldo (user_id);
CREATE INDEX IF NOT EXISTS ix_logs_seguridad_user_id ON logs_seguridad (user_id);
