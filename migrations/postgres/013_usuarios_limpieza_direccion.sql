-- Elimina las 7 columnas de direccion de usuarios.
--
-- La direccion de envio vive como snapshot JSON en pedidos.direccion_envio;
-- estas columnas nunca se leen ni se escriben (verificado sobre app, gateway
-- y frontend). Mantenerlas solo agrega superficie y confunde el modelo.
--
-- Idempotente gracias a IF EXISTS.
ALTER TABLE public.usuarios
    DROP COLUMN IF EXISTS direccion,
    DROP COLUMN IF EXISTS numero,
    DROP COLUMN IF EXISTS departamento,
    DROP COLUMN IF EXISTS comuna,
    DROP COLUMN IF EXISTS region,
    DROP COLUMN IF EXISTS ciudad,
    DROP COLUMN IF EXISTS codigo_postal;
