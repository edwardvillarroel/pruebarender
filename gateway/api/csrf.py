"""Validacion explicita de Origin en las rutas con cookie de sesion.

Defensa anti-CSRF en capa: SameSite=Strict en la cookie de refresh ya
bloquea el vector cross-site clasico, pero no cubre navegadores sin
soporte de SameSite ni el vector same-site cross-origin (otro subdominio
de apolovibes3d.cl llamando a la API con la cookie de la victima). OWASP
recomienda validar el header Origin en todo endpoint que se autentica por
cookie; en este gateway ese prefijo es /api/auth (blueprint auth), unico
lugar donde viven refresh_token y mfa_ticket.

Reglas:
  - Solo metodos de escritura (GET/HEAD/OPTIONS no mutan estado; el
    callback de Google es GET y ya se protege con el state HMAC).
  - Origin presente: debe estar en la whitelist (misma lista que CORS,
    guardada en app.config["ORIGENES_PERMITIDOS"] por create_app).
  - Origin ausente: un navegador moderno siempre lo manda en un POST
    cross-origin, asi que quien no lo trae no es un atacante con
    navegador... salvo que aun traiga la cookie de sesion: ahi no hay
    forma de saber que es legitimo y se rechaza.
"""

from flask import current_app, jsonify, request

COOKIE_REFRESH = "refresh_token"
COOKIE_MFA = "mfa_ticket"

_METODOS_ESCRITURA = frozenset({"POST", "PUT", "PATCH", "DELETE"})
_COOKIES_DE_SESION = (COOKIE_REFRESH, COOKIE_MFA)


def _rechazar():
    current_app.logger.warning(
        "Origin rechazado en %s %s (Origin=%r)",
        request.method,
        request.path,
        request.headers.get("Origin"),
    )
    return jsonify(mensaje="Origen no permitido"), 403


def validar_origin():
    """before_request del blueprint auth. Devuelve None o una respuesta 403."""
    if request.method not in _METODOS_ESCRITURA:
        return None

    origen = request.headers.get("Origin")
    if origen is not None:
        permitidos = current_app.config.get("ORIGENES_PERMITIDOS") or ()
        if origen not in permitidos:
            return _rechazar()
        return None

    if any(nombre in request.cookies for nombre in _COOKIES_DE_SESION):
        return _rechazar()
    return None
