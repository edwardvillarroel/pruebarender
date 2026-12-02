-- Agrupa en una familia los refresh tokens de una misma sesion (dispositivo).
--
-- La deteccion de reuso necesita poder revocar "esta sesion" y no todas las
-- sesiones del usuario: cerrar todos los dispositivos por una carrera entre dos
-- pestanas del mismo navegador es un falso positivo con un costo muy alto.
--
-- Orden de despliegue
-- -------------------
-- El gateway en produccion inserta `refresh_tokens` sin nombrar `familia_id`.
-- Si la columna quedara NOT NULL sin default, ese INSERT revienta y caen login
-- y refresh; y si se despliega primero el codigo nuevo, `verificar_esquema()`
-- impide que el gateway arranque. Ningun orden sobrevive solo.
--
-- Por eso la columna lleva DEFAULT: el codigo viejo sigue insertando (cada fila
-- queda como familia propia, que es exactamente el comportamiento
-- conservador), el codigo nuevo la pasa explicita y el default queda inerte.
-- Se puede quitar en una migracion de contrato cuando el codigo viejo ya no
-- este en produccion.
--
-- Backfill: no se puede reconstruir a que sesion historica pertenecia cada
-- fila, asi que cada token vigente queda como familia propia. Es lo
-- conservador: una sesion antigua nunca puede revocar a otra.
--
-- NOT NULL es a proposito: una familia nula no la barre `revocar_familia`, y la
-- deteccion de reuso fallaria en silencio justo en la fila que la necesita.
--
-- Idempotente.

ALTER TABLE public.refresh_tokens
    ADD COLUMN IF NOT EXISTS familia_id uuid;

UPDATE public.refresh_tokens
   SET familia_id = gen_random_uuid()
 WHERE familia_id IS NULL;

-- El default es lo que mantiene vivo al codigo viejo durante la ventana de
-- despliegue; el UPDATE de arriba es lo que hace falta si la columna ya
-- existia nullable de una corrida anterior.
ALTER TABLE public.refresh_tokens
    ALTER COLUMN familia_id SET DEFAULT gen_random_uuid();

ALTER TABLE public.refresh_tokens
    ALTER COLUMN familia_id SET NOT NULL;

-- Revocar una familia es un barrido por esta columna.
CREATE INDEX IF NOT EXISTS ix_refresh_tokens_familia_id
    ON public.refresh_tokens (familia_id);
