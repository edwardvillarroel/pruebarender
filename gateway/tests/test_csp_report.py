"""El receptor de reports de CSP no debe comerse el proxy ni romper.

La ruta /api/csp-report convive con el catch-all /api/<path:ruta> de
proxy_routes: si el blueprint se registra despues, el report cae al backend
como si fuera una API normal y nunca llega al log. El orden de registro es
parte del comportamiento y hay que testearlo.
"""

import json

import pytest

REPORTE = {
    "csp-report": {
        "document-uri": "https://apolovibes3d.cl/checkout",
        "violated-directive": "img-src",
        "blocked-uri": "https://ejemplo.atacante.com/pixel.png",
        "disposition": "report-only",
    }
}


@pytest.fixture
def app(monkeypatch):
    from gateway.infrastructure import esquema

    monkeypatch.setattr(esquema, "verificar_esquema", lambda: None)

    from gateway import create_app

    aplicacion = create_app()
    aplicacion.config.update(TESTING=True)
    return aplicacion


@pytest.fixture
def cliente(app):
    return app.test_client()


def _post_reporte(cliente, cuerpo=None, content_type="application/csp-report"):
    return cliente.post(
        "/api/csp-report",
        data=cuerpo if cuerpo is not None else json.dumps(REPORTE),
        content_type=content_type,
    )


def test_el_report_llega_al_receptor_y_no_al_proxy(cliente, monkeypatch):
    """La ruta no debe caer en el catch-all que reenvia al backend."""
    from gateway.api.routes import proxy_routes

    def _reenviar_explosiona(*_args, **_kwargs):
        raise AssertionError("el report de CSP llego al proxy")

    monkeypatch.setattr(proxy_routes, "reenviar", _reenviar_explosiona)

    respuesta = _post_reporte(cliente)

    assert respuesta.status_code == 204


def test_el_report_se_loguea_con_su_directiva(cliente, caplog):
    import logging

    with caplog.at_level(logging.WARNING, logger="gateway.csp"):
        respuesta = _post_reporte(cliente)

    assert respuesta.status_code == 204
    mensajes = [r.getMessage() for r in caplog.records]
    assert any("img-src" in m for m in mensajes), mensajes


def test_responde_204_tambien_si_el_cuerpo_es_invalido(cliente):
    """Un body roto no puede tumbar el endpoint: se pierde el report igual."""
    respuesta = _post_reporte(cliente, cuerpo="esto no es json", content_type="text/plain")

    assert respuesta.status_code == 204


def test_un_cuerpo_gigante_se_trunca_y_no_revienta(cliente, caplog):
    """El limite protege el disco; el report igual queda registrado."""
    import logging

    gigante = json.dumps({"csp-report": {"nota": "x" * 100_000}})

    with caplog.at_level(logging.WARNING, logger="gateway.csp"):
        respuesta = _post_reporte(cliente, cuerpo=gigante)

    assert respuesta.status_code == 204
    registros = [r.getMessage() for r in caplog.records]
    assert any("truncado" in m for m in registros), registros


def test_el_report_no_exige_autenticacion_ni_cors_previo(cliente):
    """El navegador lo manda sin cookies ni Authorization."""
    respuesta = _post_reporte(cliente)

    assert respuesta.status_code == 204
    assert respuesta.data == b""


def test_el_catch_all_del_proxy_sigue_vivo_para_las_demas_rutas(cliente, monkeypatch):
    """Regresión del orden: /api/csp-report no debe apagar el proxy.

    Se verificó invirtiendo el orden de registro en register_blueprints: el
    report sigue llegando al receptor porque Flask resuelve por especificidad.
    Este test protege lo otro, que es lo que sí se rompería si alguien
    registrara los blueprints mal: que /api/csp-report fuera lo único con
    ruta propia y las demás llamadas al proxy quedaran sin servir.
    """
    from gateway.api.routes import proxy_routes

    reenviadas = []

    def _reenviar(ruta, *args, **kwargs):
        reenviadas.append(ruta)
        return b"{}", 200, {"Content-Type": "application/json; charset=utf-8"}

    monkeypatch.setattr(proxy_routes, "reenviar", _reenviar)

    assert cliente.get("/api/productos").status_code == 200
    assert reenviadas == ["productos"]

    assert _post_reporte(cliente).status_code == 204
    # El report no se coló al proxy.
    assert reenviadas == ["productos"]
