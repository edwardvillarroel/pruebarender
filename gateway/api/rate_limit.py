
from flask import request
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address


def _ip_real() -> str:
    # Render agrega la IP real del cliente en la PRIMERA posicion de
    # X-Forwarded-For y los hops internos (10.x) se van agregando al
    # final: "we set the first IP in the list to the real client IP".
    # Tomar la ultima entrada hacia la clave un nodo interno compartido
    # por todos los usuarios detras del mismo hop (bucket unico).
    forwarded = request.headers.get("X-Forwarded-For", "")
    if forwarded:
        primera = forwarded.split(",")[0].strip()
        if primera:
            return primera
    return get_remote_address()


# Limite general para las rutas SIN decorador propio (health, csp-report,
# logout, me, mfa/*, google/callback, fallback SPA). Las rutas con
# @limiter.limit() conservan su limite especifico: Flask-Limiter solo
# agrega los defaults cuando todos los decorados los desactivan.
limiter = Limiter(key_func=_ip_real, default_limits=["120 per minute"])
