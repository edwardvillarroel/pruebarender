"""BFF: el access token vive en una cookie httpOnly, no en el cuerpo JSON.

El objetivo del item es que un XSS no pueda leer el access token: si va en
el cuerpo del login o del refresh, el script lo lee en cada renovacion. Estos
tests fijan que:

  - el cuerpo JSON solo trae `user`,
  - el access va en su cookie httpOnly con path /api,
  - la cookie autentica sola, sin header Authorization,
  - el header sigue teniendo prioridad (rollout compatible con el frontend
    viejo, que todavía manda `Authorization`),
  - el guard de Origin ahora cubre todo /api/, no solo /api/auth,
  - y el SPA servido por el propio gateway no se come el guard.
"""

import uuid

import pytest

from gateway.api.csrf import COOKIE_REFRESH

ACCESS = "access_token"
ORIGEN_OK = "http://localhost:5173"  # default de CORS_ORIGINS en tests
ORIGEN_MALO = "https://evil.example"
ORIGEN_API = "http://localhost"  # el host del test client es `localhost`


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


def _sesion_falsa():
    return {
        "access_token": "access-falso",
        "refresh_token": "refresh-falso",
        "user": {
            "id": str(uuid.uuid4()),
            "email": "ana@example.cl",
            "rol": "cliente",
        },
    }


def _cookie_de(respuesta, nombre):
    """El header Set-Cookie de `nombre`, o None.

    Werkzeug expone solo el primero en `headers.get("Set-Cookie")`, asi que
    hay que recorrer la lista completa para mirar la cookie de access.
    """
    for cabecera in respuesta.headers.getlist("Set-Cookie"):
        if cabecera.startswith(f"{nombre}="):
            return cabecera
    return None


def _valor_de_cookie(cookie):
    """El par `nombre=valor` de un header Set-Cookie, sin los atributos."""
    return cookie.split(";")[0].strip()


def _access_real(app):
    from flask_jwt_extended import create_access_token

    with app.app_context():
        return create_access_token(
            identity=str(uuid.uuid4()),
            additional_claims={"rol": "cliente", "email": "ana@example.cl"},
        )


# --- El cuerpo no expone el access token ---


def test_el_login_entrega_el_access_en_cookie_y_no_en_el_body(
    cliente, monkeypatch
):
    from gateway.api.routes import auth_routes

    monkeypatch.setattr(
        auth_routes, "requiere_captcha_para_login", lambda email: False
    )
    monkeypatch.setattr(
        auth_routes, "iniciar_sesion", lambda *a, **k: _sesion_falsa()
    )

    respuesta = cliente.post(
        "/api/auth/login",
        json={"email": "ana@example.cl", "password": "x"},
        headers={"Origin": ORIGEN_OK},
    )

    assert respuesta.status_code == 200
    cuerpo = respuesta.get_json()
    assert "access_token" not in cuerpo
    assert cuerpo["user"]["email"] == "ana@example.cl"
    assert _cookie_de(respuesta, COOKIE_REFRESH)
    assert _cookie_de(respuesta, ACCESS)


def test_el_refresh_tambien_deja_el_access_en_cookie_y_no_en_el_body(
    cliente, monkeypatch
):
    from gateway.api.routes import auth_routes

    monkeypatch.setattr(auth_routes, "_jti_del_cookie", lambda: "jti-test")
    monkeypatch.setattr(
        auth_routes, "rotar_refresh", lambda *a, **k: _sesion_falsa()
    )
    cliente.set_cookie(COOKIE_REFRESH, "refresh-viejo", path="/api/auth")

    respuesta = cliente.post("/api/auth/refresh", headers={"Origin": ORIGEN_OK})

    assert respuesta.status_code == 200
    assert "access_token" not in respuesta.get_json()
    assert respuesta.get_json()["user"]
    # El primero es el de refresh: es el que leen los tests de rotacion.
    assert _cookie_de(respuesta, COOKIE_REFRESH)
    assert _cookie_de(respuesta, ACCESS)


def test_la_cookie_de_access_es_httponly_y_de_path_api(cliente, app, monkeypatch):
    from gateway.api.routes import auth_routes

    monkeypatch.setattr(
        auth_routes, "requiere_captcha_para_login", lambda email: False
    )
    monkeypatch.setattr(
        auth_routes, "iniciar_sesion", lambda *a, **k: _sesion_falsa()
    )

    respuesta = cliente.post(
        "/api/auth/login",
        json={"email": "ana@example.cl", "password": "x"},
        headers={"Origin": ORIGEN_OK},
    )

    cookie = _cookie_de(respuesta, ACCESS)
    assert "HttpOnly" in cookie
    assert "Path=/api" in cookie
    # Sin HttpOnly el script de un XSS la lee con document.cookie.
    assert f"SameSite={app.config['COOKIE_SAMESITE']}" in cookie


# --- La cookie autentica ---


def test_la_cookie_de_access_autentica_sin_header(cliente, app, monkeypatch):
    from gateway.api.routes import auth_routes

    monkeypatch.setattr(
        auth_routes,
        "obtener_perfil",
        lambda user_id: {"id": user_id, "rol": "cliente"},
    )

    sin_cookie = cliente.get("/api/auth/me")
    assert sin_cookie.status_code == 401

    cliente.set_cookie(ACCESS, _access_real(app), path="/api")
    con_cookie = cliente.get("/api/auth/me")

    assert con_cookie.status_code == 200
    assert con_cookie.get_json()["user"]["rol"] == "cliente"


def test_el_header_sigue_ganando_sobre_la_cookie(cliente, app, monkeypatch):
    """Rollout: mientras el frontend viejo mande `Authorization`, manda ese.

    Con JWT_TOKEN_LOCATION = ["headers", "cookies"] la libreria corta en la
    primera ubicacion que trae token, asi que un frontend desactualizado no
    se rompe al desplegar el gateway.
    """
    from gateway.api.routes import auth_routes

    monkeypatch.setattr(
        auth_routes,
        "obtener_perfil",
        lambda user_id: {"id": user_id, "rol": "cliente"},
    )
    cliente.set_cookie(ACCESS, "cookie-basura", path="/api")

    respuesta = cliente.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {_access_real(app)}"},
    )

    assert respuesta.status_code == 200


def test_el_logout_borra_ambas_cookies(cliente, monkeypatch):
    from gateway.api.routes import auth_routes

    monkeypatch.setattr(auth_routes, "_jti_del_cookie", lambda: None)
    cliente.set_cookie(COOKIE_REFRESH, "refresh-viejo", path="/api/auth")
    cliente.set_cookie(ACCESS, "access-viejo", path="/api")

    respuesta = cliente.post("/api/auth/logout", headers={"Origin": ORIGEN_OK})

    assert respuesta.status_code == 200
    assert _valor_de_cookie(_cookie_de(respuesta, COOKIE_REFRESH)) == (
        f"{COOKIE_REFRESH}="
    )
    assert _valor_de_cookie(_cookie_de(respuesta, ACCESS)) == f"{ACCESS}="


# --- El guard de Origin ahora es de toda la API ---


def _reenviar_siendo_stub(monkeypatch):
    def falso_reenviar(*_args, **_kwargs):
        return b"{}", 200, {"Content-Type": "application/json; charset=utf-8"}

    monkeypatch.setattr(
        "gateway.api.routes.proxy_routes.reenviar", falso_reenviar
    )


def test_un_post_al_proxy_con_cookie_sin_origin_se_rechaza(cliente):
    """Antes solo se protegia /api/auth; el access ahora esta en cookie."""
    cliente.set_cookie(ACCESS, "access-viejo", path="/api")

    respuesta = cliente.post("/api/pedidos", json={})

    assert respuesta.status_code == 403


def test_un_post_al_proxy_con_origin_malo_se_rechaza(cliente):
    cliente.set_cookie(ACCESS, "access-viejo", path="/api")

    respuesta = cliente.post(
        "/api/pedidos", json={}, headers={"Origin": ORIGEN_MALO}
    )

    assert respuesta.status_code == 403


def test_un_post_al_proxy_con_origin_valido_pasa(cliente, monkeypatch):
    _reenviar_siendo_stub(monkeypatch)
    cliente.set_cookie(ACCESS, "access-viejo", path="/api")

    respuesta = cliente.post(
        "/api/pedidos", json={}, headers={"Origin": ORIGEN_OK}
    )

    assert respuesta.status_code == 200


def test_el_spa_servido_por_el_gateway_no_se_come_el_guard(
    cliente, monkeypatch
):
    """El SPA montado en la propia API manda Origin = host de la API, que
    por definicion no esta en CORS_ORIGINS (ahi esta el dominio del front)."""
    _reenviar_siendo_stub(monkeypatch)
    cliente.set_cookie(ACCESS, "access-viejo", path="/api")

    respuesta = cliente.post(
        "/api/pedidos", json={}, headers={"Origin": ORIGEN_API}
    )

    assert respuesta.status_code == 200


def test_un_get_con_cookie_no_se_ve_afectado_por_el_guard(
    cliente, app, monkeypatch
):
    """GET no muta estado: el guard no lo toca, venga el Origin que venga."""
    from gateway.api.routes import auth_routes

    monkeypatch.setattr(
        auth_routes, "obtener_perfil", lambda user_id: {"id": user_id}
    )
    cliente.set_cookie(ACCESS, _access_real(app), path="/api")

    respuesta = cliente.get("/api/auth/me", headers={"Origin": ORIGEN_MALO})

    assert respuesta.status_code == 200
