from functools import wraps

from flask import jsonify
from flask_jwt_extended import get_jwt, jwt_required

from gateway.infrastructure.token_service import TIPO_TICKET_MFA


def es_ticket_mfa(claims) -> bool:
    """Un ticket de MFA prueba la contraseña, no el segundo factor."""

    return bool(claims) and claims.get("tipo") == TIPO_TICKET_MFA


def sesion_requerida():
    """Como @jwt_required(), pero rechaza los tickets de MFA.

    El ticket de MFA se emite con create_access_token, asi que por si solo
    pasaria @jwt_required(). Este decorador exige una sesion completa y deja
    el ticket unicamente para /auth/mfa/verificar.
    """

    def decorator(fn):
        @wraps(fn)
        @jwt_required()
        def wrapper(*args, **kwargs):
            if es_ticket_mfa(get_jwt()):
                return jsonify(mensaje="Verificación de MFA pendiente"), 401
            return fn(*args, **kwargs)

        return wrapper

    return decorator
