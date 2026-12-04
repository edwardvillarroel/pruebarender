"""Validacion explicita de Origin en las rutas con cookie de sesion.

Defensa anti-CSRF en capa: SameSite=Strict en las cookies de sesion ya
bloquea el vector cross-site clasico, pero no cubre navegadores sin
soporte de SameSite ni el vector same-site cross-origin (otro subdominio
de apolovibes3d.cl llamando a la API con la cookie de la victima). OWASP
recomienda validar el header Origin en todo endpoint que se autentica por
cookie.

Desde el BFF eso ya no es solo /api/auth: el access token tambien vive en
una cookie, asi que el guard pasa a nivel de aplicacion y cubre todo el
prefijo /api/ (el proxy incluido).

Reglas:
  - Solo metodos de escritura (GET/HEAD/OPTIONS no mutan estado; el
    callback de Google es GET y ya se protege con el state HMAC).
  - Origin presente: debe estar en la whitelist (misma lista que CORS,
    guardada en app.config["ORIGENES_PERMITIDOS"] por create_app) o ser el
    propio host de la API (SPA servido por el gateway).
  - Origin ausente: un navegador moderno siempre lo manda en un POST
    cross-origin, asi que quien no lo trae no es un atacante con
    navegador... salvo que aun traiga una cookie de sesion: ahi no hay
    forma de saber que es legitimo y se rechaza.
"""

from urllib.parse import urlparse

from flask import current_app, jsonify, request

COOKIE_REFRESH = "refresh_token"
COOKIE_MFA = "mfa_ticket"

_METODOS_ESCRITURA = frozenset({"POST", "PUT", "PATCH", "DELETE"})

# No muta estado del usuario y no tiene sesion que explotar: el navegador
# manda el report de CSP sin cookies y sin CORS previo, y rechazado el
# report se pierde en silencio (test_csp_report.py fija este contrato).
_RUTAS_EXENTAS = ("/api/csp-report",)


def _cookies_de_sesion():
    # El nombre del access lo lee de la config porque es la unica fuente
    # de verdad (JWT_ACCESS_COOKIE_NAME); si alguien lo cambia, el guard
    # sigue cubriendo la cookie nueva sin tocar este modulo.
    access = current_app.config.get("JWT_ACCESS_COOKIE_NAME") or "access_token"
    return (COOKIE_REFRESH, COOKIE_MFA, access)


def _rechazar():
    current_app.logger.warning(
        "Origin rechazado en %s %s (Origin=%r)",
        request.method,
        request.path,
        request.headers.get("Origin"),
    )
    return jsonify(mensaje="Origen no permitido"), 403


def _es_mismo_origen(origen: str) -> bool:
    """True si el Origin apunta al propio host de la API.

    Cubre el caso del SPA servido por el propio gateway (FRONTEND_BASE_URL):
    ahi el Origin es el host de la API y por definicion no esta en
    CORS_ORIGINS, que lista el dominio del frontend. Se compara solo el
    host: el esquema lo fija el proxy delante (LiteSpeed/Render terminan en
    http) y un navegador no puede inventar un Origin con el host ajeno.
    """
    host = urlparse(origen).netloc
    return bool(host) and host == request.host


def validar_origin():
    """before_request a nivel de aplicacion. Devuelve None o un 403."""
    if request.method not in _METODOS_ESCRITURA:
        return None
    if not request.path.startswith("/api/"):
        return None
    if request.path in _RUTAS_EXENTAS:
        return None

    origen = request.headers.get("Origin")
    if origen is not None:
        permitidos = current_app.config.get("ORIGENES_PERMITIDOS") or ()
        if origen in permitidos or _es_mismo_origen(origen):
            return None
        return _rechazar()

    if any(nombre in request.cookies for nombre in _cookies_de_sesion()):
        return _rechazar()
    return None
