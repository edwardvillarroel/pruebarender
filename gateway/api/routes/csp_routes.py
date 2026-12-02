"""Receptor de reports de Content-Security-Policy.

El frontend (Apache) emite `Content-Security-Policy-Report-Only` con
`report-uri` apuntando aca. Mientras el header esta en modo report-only, cada
violation que detecte el navegador llega como POST y solo se loguea: nada se
bloquea, asi que un origin mal puesto se ve en los logs antes de romper a los
usuarios.

Cuando los reports dejen de aparecer, el header pasa a enforce y esta ruta
sigue siendo util: es la unica forma de enterarse de que algo quedo fuera.

El body no se valida con esquema: los navegadores mandan `csp-report`
(Chrome/Safari) o un array (Reporting API), y rechazar por forma seria perder
el report justamente cuando mas sirve. Se trunca para que un payload grande no
llene el disco.
"""

import logging

from flask import Blueprint, request

_log = logging.getLogger("gateway.csp")

csp_bp = Blueprint("csp", __name__)

_LIMITE_CUERPO = 8192


@csp_bp.post("/csp-report")
def recibir_report_csp():
    cuerpo = request.get_data(cache=True, as_text=True) or ""
    if len(cuerpo) > _LIMITE_CUERPO:
        cuerpo = cuerpo[:_LIMITE_CUERPO] + "...[truncado]"

    origen = request.headers.get("Origin") or request.headers.get("Referer") or "-"
    _log.warning("CSP report desde %s: %s", origen, cuerpo or "(vacio)")

    # 204: el navegador no espera cuerpo y un 200 con JSON dispararia CORS
    # preflight en algunos navegadores por el Content-Type de la respuesta.
    return "", 204
