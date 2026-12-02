from flask import Flask


def register_blueprints(app: Flask) -> None:
    from gateway.api.routes.auth_routes import auth_bp
    from gateway.api.routes.csp_routes import csp_bp
    from gateway.api.routes.health_routes import health_bp
    from gateway.api.routes.proxy_routes import proxy_bp

    app.register_blueprint(auth_bp, url_prefix="/api")
    # El orden aca NO es critico: Flask resuelve /api/csp-report por
    # especificidad y el catch-all /api/<path:ruta> de proxy no se lo traga
    # (verificado invirtiendo el orden en test_csp_report.py). Va primero solo
    # para que se lea junto al resto de rutas propias antes del proxy.
    app.register_blueprint(csp_bp, url_prefix="/api")
    app.register_blueprint(proxy_bp, url_prefix="/api")
    app.register_blueprint(health_bp)