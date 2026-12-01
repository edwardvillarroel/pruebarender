from flask import Blueprint, Response, request
from flask_jwt_extended import get_jwt, verify_jwt_in_request
from flask_jwt_extended.exceptions import NoAuthorizationError, InvalidHeaderError
import jwt as pyjwt
from gateway.api.rate_limit import limiter
from gateway.api.sesion import es_ticket_mfa
from gateway.infrastructure.proxy import reenviar

proxy_bp = Blueprint("proxy", __name__)

_RUTAS_CRON = frozenset({"/api/admin/cotizaciones/purgar"})


def _no_es_ruta_cron() -> bool:
    return request.path.rstrip("/") not in _RUTAS_CRON


@proxy_bp.route("/<path:ruta>", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
@limiter.limit("5 per minute", exempt_when=_no_es_ruta_cron)
def proxy(ruta):
    claims = {}
    try:
        verify_jwt_in_request(optional=True)
        claims = get_jwt() or {}
    except (NoAuthorizationError, InvalidHeaderError, pyjwt.InvalidTokenError):
        claims = {}

    cabeceras_internas = {}
    if claims and not es_ticket_mfa(claims):
        cabeceras_internas = {
            "X-User-Id": claims.get("sub") or "",
            "X-User-Rol": claims.get("rol") or "",
        }
    contenido, status, cabeceras = reenviar(ruta, request, cabeceras_internas)
    tipo = cabeceras.get("Content-Type") or cabeceras.get("content-type") or "application/json; charset=utf-8"
    respuesta = Response(contenido, status=status, content_type=tipo)
    for clave, valor in cabeceras.items():
        if clave.lower() != "content-type":
            respuesta.headers[clave] = valor
    return respuesta
