"""Rechazos de sesion que antes salian en silencio.

El arbol de refresh tiene dos nodos sin registro (R1: cookie firmada pero
ilegible; R2: jti sin fila en refresh_tokens) y el access token invalido en
`sesion_requerida` tampoco se escribia en logs_seguridad. Estos tests fijan
que los tres eventos lleguen a la tabla, y que los caducados NO: el ciclo de
vida normal de un access de 15 min no es un evento de seguridad.

Contrato extra: un fallo de la base en el registro no puede convertir un 401
en un 500 (`registrar_log_seguro`).
"""

import uuid
from datetime import timedelta

import pytest

from gateway.application import auth as auth_app
from gateway.infrastructure import repositorios

ORIGEN_OK = "http://localhost:5173"


@pytest.fixture
def app(monkeypatch):
    from gateway.infrastructure import esquema

    monkeypatch.setattr(esquema, "verificar_esquema", lambda: None)
    monkeypatch.setenv("CORS_ORIGINS", ORIGEN_OK)

    from gateway import create_app

    aplicacion = create_app()
    aplicacion.config.update(TESTING=True)
    return aplicacion


@pytest.fixture
def cliente(app):
    return app.test_client()


@pytest.fixture
def eventos(monkeypatch):
    """Captura lo que llegaria a logs_seguridad, sin tocar la base."""
    registrados = []

    def _registrar(evento, user_id, ip, detalle):
        registrados.append((evento, user_id, ip, detalle))

    monkeypatch.setattr(repositorios, "registrar_log", _registrar)
    return registrados


def _access_caducado(app):
    from flask_jwt_extended import create_access_token

    with app.app_context():
        return create_access_token(
            identity=str(uuid.uuid4()),
            expires_delta=timedelta(seconds=-1),
        )


def test_un_refresh_ilegible_se_registra_en_logs(cliente, eventos):
    cliente.set_cookie("refresh_token", "basura", path="/api/auth")

    respuesta = cliente.post(
        "/api/auth/refresh", headers={"Origin": ORIGEN_OK}
    )

    assert respuesta.status_code == 401
    assert [evento for evento, *_ in eventos] == ["refresh_token_invalido"]
    assert "ilegible" in eventos[0][3]


def test_un_refresh_caducado_no_se_registra(cliente, app, eventos):
    """R5 (expirada) la cubre la fila de refresh_tokens; aca no hay nada
    que investigar y solo se encharcaria la bitacora."""
    from flask_jwt_extended import create_refresh_token

    with app.app_context():
        caducado = create_refresh_token(
            identity=str(uuid.uuid4()), expires_delta=timedelta(seconds=-1)
        )
    cliente.set_cookie("refresh_token", caducado, path="/api/auth")

    respuesta = cliente.post(
        "/api/auth/refresh", headers={"Origin": ORIGEN_OK}
    )

    assert respuesta.status_code == 401
    assert eventos == []


def test_un_jti_sin_fila_se_registra_en_logs(monkeypatch, eventos):
    monkeypatch.setattr(repositorios, "buscar_refresh", lambda jti: None)

    with pytest.raises(auth_app.CredencialesInvalidas):
        auth_app.rotar_refresh("jti-inexistente", "203.0.113.7", None)

    assert [evento for evento, *_ in eventos] == ["refresh_jti_desconocido"]
    assert eventos[0][2] == "203.0.113.7"


def test_un_access_token_ilegible_se_registra_en_logs(cliente, eventos):
    respuesta = cliente.get(
        "/api/auth/me", headers={"Authorization": "Bearer basura"}
    )

    assert respuesta.status_code == 422
    assert [evento for evento, *_ in eventos] == ["access_token_invalido"]


def test_un_access_token_caducado_no_se_registra(cliente, app, eventos):
    respuesta = cliente.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {_access_caducado(app)}"},
    )

    assert respuesta.status_code == 401
    assert eventos == []


def test_si_la_base_ca_no_se_convierte_un_401_en_500(cliente, monkeypatch):
    def _rota(*_args, **_kwargs):
        raise RuntimeError("base caida")

    monkeypatch.setattr(repositorios, "registrar_log", _rota)

    respuesta = cliente.get(
        "/api/auth/me", headers={"Authorization": "Bearer basura"}
    )

    assert respuesta.status_code == 422
