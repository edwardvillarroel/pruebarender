
import logging
import os
from pathlib import Path

from flask import Flask, jsonify, redirect, send_from_directory
from flask_cors import CORS
from flask_jwt_extended import JWTManager

from gateway.api.csrf import validar_origin
from gateway.api.rate_limit import limiter, _ip_real
from gateway.config import Config
from gateway.infrastructure.repositorios import registrar_log_seguro

_log = logging.getLogger("gateway")


def create_app(config_class: type[Config] = Config) -> Flask:
    app = Flask(__name__)
    app.config.from_object(config_class)

    @app.get("/health")
    def health():
        return jsonify(status="ok"), 200

    origenes = [
        origen.strip()
        for origen in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",")
        if origen.strip()
    ]
    if "*" in origenes:
        _log.warning(
            "CORS_ORIGINS contiene '*'; se ignora porque las cookies exigen origen exacto."
        )
        origenes = [origen for origen in origenes if origen != "*"]
    CORS(app, origins=origenes, supports_credentials=True)
    # Misma whitelist para el guard de Origin de gateway/api/csrf.py.
    app.config["ORIGENES_PERMITIDOS"] = list(origenes)
    # Guard anti-CSRF a nivel de aplicacion sobre todo /api/: desde el BFF
    # el access token vive en una cookie, asi que ya no protege solo al
    # blueprint auth. Flask corre los before_request de la app antes que los
    # del blueprint, asi que este ve la request antes que cualquier ruta.
    app.before_request(validar_origin)
    gestor_jwt = JWTManager(app)

    @gestor_jwt.invalid_token_loader
    def _registrar_access_invalido(motivo):
        # Access token presente pero ilegible/firmado con otra clave. Los
        # caducados tienen loader propio (expired_token_loader) y ahi no se
        # registra: el ciclo de vida normal de 15 min no es un evento.
        registrar_log_seguro(
            "access_token_invalido",
            None,
            _ip_real()[:45],
            str(motivo)[:500],
        )
        # Misma respuesta que el callback por defecto (422 + msg).
        return jsonify(msg=motivo), 422

    limiter.init_app(app)

    @app.after_request
    def _cabeceras_seguridad(respuesta):
        respuesta.headers["X-Frame-Options"] = "DENY"
        if (respuesta.content_type or "").startswith("application/json"):
            respuesta.headers["Cache-Control"] = "no-store"
        if app.config.get("COOKIE_SECURE", True):
            respuesta.headers["Strict-Transport-Security"] = (
                "max-age=31536000; includeSubDomains"
            )
            respuesta.headers["X-Content-Type-Options"] = "nosniff"
            respuesta.headers["Referrer-Policy"] = "no-referrer"
        return respuesta

    from gateway.api import register_blueprints

    register_blueprints(app)

    _montar_frontend_produccion(app)

    from gateway.infrastructure.esquema import verificar_esquema

    try:
        verificar_esquema()
    except Exception as exc:
        raise RuntimeError(
            "El gateway no pudo verificar el esquema de su base de datos. "
            "Revisa DATABASE_URL/PG_DSN (o POSTGRES_*), que la base sea "
            f"accesible y que migrations/postgres/ esté aplicado. Causa original: {exc}"
        ) from exc

    return app


def _ruta_dist_absoluta(app: Flask) -> Path | None:

    valor = str(app.config.get("FRONTEND_DIST", "")).strip()
    if not valor:
        return None
    dist = Path(valor).resolve()
    if not dist.is_dir():
        return None
    return dist


def _montar_frontend_produccion(app: Flask) -> None:

    dist = _ruta_dist_absoluta(app)
    if dist is None:
        return

    base = str(app.config.get("FRONTEND_BASE_URL", "/")).strip("/")
    ruta_base = f"/{base}" if base else ""

    def spa(ruta: str = ""):
        if ruta.startswith("api/"):
            return jsonify(mensaje="Recurso no encontrado"), 404
        archivo = dist / ruta
        if ruta and archivo.is_file():
            return send_from_directory(dist, ruta, max_age=31536000)
        return send_from_directory(dist, "index.html", max_age=0)

    if ruta_base:
        @app.get(ruta_base, defaults={"ruta": ""}, strict_slashes=False)
        @app.get(f"{ruta_base}/<path:ruta>", strict_slashes=False)
        def spa_con_prefijo(ruta: str = ""):
            return spa(ruta)

        @app.get("/")
        def pagina_raiz():
            return redirect(ruta_base)
    else:
        @app.get("/", strict_slashes=False)
        @app.get("/<path:ruta>", strict_slashes=False)
        def spa_raiz(ruta: str = ""):
            return spa(ruta)