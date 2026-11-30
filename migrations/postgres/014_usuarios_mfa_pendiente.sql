-- Guarda el secreto TOTP que todavia no fue verificado.
--
-- /auth/mfa/configurar no debe reemplazar el secreto activo ni apagar
-- mfa_activo: solo deja un secreto pendiente. /auth/mfa/activar lo promueve
-- recien despues de verificar un codigo TOTP valido.
--
-- Idempotente gracias a IF NOT EXISTS.
ALTER TABLE public.usuarios
    ADD COLUMN IF NOT EXISTS mfa_secret_pendiente varchar(64);
