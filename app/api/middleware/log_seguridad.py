"""Registro de rechazos de seguridad del backend en `logs_seguridad`.

El backend no esta expuesto (bind loopback + INTERNAL_SECRET), pero un 401/403
aca significa que o el gateway llego con un secreto distinto (rotacion de
INTERNAL_SECRET a medias) o alguien llego al servicio por otro lado. Los dos
casos merecen quedar en la misma bitacora de seguridad que escribe el gateway.

Fail-open: si la base no esta disponible el evento se pierde, pero la
respuesta de seguridad nunca se convierte en un 500.
"""

import logging

from flask import current_app, has_request_context, request
from sqlalchemy import text

from app.infrastructure.database.connection import db

_log = logging.getLogger(__name__)

_IP_MAXIMA = 45  # columna ip de logs_seguridad
_DETALLE_MAXIMO = 500  # columna detalle de logs_seguridad


def _ip_del_cliente() -> str:
    # El gateway no reenvia X-Forwarded-For al backend (ver
    # gateway/infrastructure/proxy.py), asi que en produccion queda el
    # loopback del propio contenedor. Se registra igual: es el mismo dato
    # que usa la auditoria existente y la columna admite NULL.
    forwarded = request.headers.get("X-Forwarded-For") or ""
    ip = forwarded.split(",")[0].strip() or request.remote_addr or ""
    return ip[:_IP_MAXIMA]


def guardar_en_bd(evento, *, user_id=None, ip=None, detalle=None):
    """INSERT directo en `logs_seguridad`.

    Es tabla del gateway y no tiene modelo ORM en este backend; se escribe
    con SQL crudo a proposito para no inventar un modelo que nadie mas usa.
    """
    db.session.execute(
        text(
            "INSERT INTO logs_seguridad (evento, user_id, ip, detalle) "
            "VALUES (:evento, :user_id, :ip, :detalle)"
        ),
        {
            "evento": evento[:50],
            "user_id": user_id,
            "ip": ip,
            "detalle": (detalle or "")[:_DETALLE_MAXIMO],
        },
    )
    db.session.commit()


def registrar_rechazo(evento: str, detalle: str, *, user_id=None) -> None:
    if not has_request_context():
        return
    guardar = current_app.config.get("LOG_SEGURIDAD_SERVICE")
    if guardar is None:
        return
    try:
        guardar(evento, user_id=user_id, ip=_ip_del_cliente(), detalle=detalle)
    except Exception:
        try:
            db.session.rollback()
        except Exception:  # noqa: BLE001 - la limpieza tampoco puede romper el 401
            pass
        _log.warning(
            "No se pudo registrar %r en logs_seguridad", evento, exc_info=True
        )
