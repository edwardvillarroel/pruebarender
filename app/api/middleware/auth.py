import hmac
from functools import wraps

from flask import current_app, jsonify, request

from app.api.middleware.log_seguridad import registrar_rechazo


def _es_cliente_interno_valido() -> bool:

    secreto = current_app.config.get("INTERNAL_SECRET") or ""
    if not secreto:
        return False
    recibido = request.headers.get("X-Internal-Secret") or ""
    return hmac.compare_digest(recibido.encode("utf-8"), secreto.encode("utf-8"))


def requiere_sesion():

    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            if not request.headers.get("X-User-Id") or not _es_cliente_interno_valido():
                # X-User-Id no es confiable aca: sin secreto valido puede
                # ser lo que sea, por eso el evento queda sin usuario.
                registrar_rechazo(
                    "backend_rechazo_sesion",
                    f"{request.method} {request.path}: falta X-User-Id o "
                    "el secreto interno no coincide",
                )
                return jsonify(mensaje="Sesión requerida"), 401
            return fn(*args, **kwargs)
        return wrapper
    return decorator


def rol_requerido(*roles: str):

    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            secreto_valido = _es_cliente_interno_valido()
            if not secreto_valido or (
                request.headers.get("X-User-Rol") not in roles
            ):
                registrar_rechazo(
                    "backend_rechazo_rol",
                    f"{request.method} {request.path}: rol "
                    f"'{request.headers.get('X-User-Rol')}' no esta en "
                    f"{roles}",
                    # Con secreto invalido la cabecera no es de quien dice
                    # ser: no se registra un usuario inventado.
                    user_id=(
                        request.headers.get("X-User-Id")
                        if secreto_valido
                        else None
                    ),
                )
                return jsonify(mensaje="No autorizado"), 403
            return fn(*args, **kwargs)

        return wrapper

    return decorator


def usuario_actual():
    return request.headers.get("X-User-Id")


def usuario_confiable():

    if not _es_cliente_interno_valido():
        return None
    return usuario_actual()


def rol_actual():
    return request.headers.get("X-User-Rol")
