"""Validacion de Origin en /api (defensa anti-CSRF explicita).

SameSite=Strict en las cookies de sesion es la primera linea, pero no
cubre navegadores sin soporte ni el vector same-site cross-origin (otro
subdominio llamando a la API con la cookie de la victima). Estos tests
fijan el contrato del before_request de gateway/api/csrf.py, que desde el
BFF corre a nivel de aplicacion sobre todo el prefijo /api/ (el access
token tambien vive en cookie).
"""

import json

import pytest

ORIGEN_OK = "http://localhost:5173"  # default de CORS_ORIGINS en tests
ORIGEN_MALO = "https://evil.example"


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


def test_un_post_de_auth_sin_cookie_pasa_el_guard(cliente):
    """Sin cookie no hay credencial que explotar: llega a la ruta."""
    respuesta = cliente.post("/api/auth/refresh", headers={"Origin": ORIGEN_OK})

    # 401 de la propia ruta (no hay sesion), no 403 del guard.
    assert respuesta.status_code == 401


# Ojo: el test client de Werkzeug descarta el header Cookie manual; la
# cookie se simula con set_cookie() (ademas respeta el path, como el navegador).
def test_refresh_con_cookie_y_origin_valido_pasa_el_guard(cliente):
    cliente.set_cookie("refresh_token", "invalido", path="/api/auth")
    respuesta = cliente.post("/api/auth/refresh", headers={"Origin": ORIGEN_OK})

    assert respuesta.status_code == 401  # llego a la ruta


def test_refresh_con_cookie_y_origin_malo_se_rechaza(cliente):
    cliente.set_cookie("refresh_token", "invalido", path="/api/auth")
    respuesta = cliente.post("/api/auth/refresh", headers={"Origin": ORIGEN_MALO})

    assert respuesta.status_code == 403


def test_refresh_con_cookie_sin_origin_se_rechaza(cliente):
    """Reusar la cookie sin navegador no trae Origin: se niega."""
    cliente.set_cookie("refresh_token", "invalido", path="/api/auth")
    respuesta = cliente.post("/api/auth/refresh")

    assert respuesta.status_code == 403


def test_origin_null_se_rechaza(cliente):
    """El 'Origin: null' de un sandbox de iframe no esta en la whitelist."""
    cliente.set_cookie("refresh_token", "invalido", path="/api/auth")
    respuesta = cliente.post("/api/auth/refresh", headers={"Origin": "null"})

    assert respuesta.status_code == 403


def test_login_sin_cookie_con_origin_malo_se_rechaza(cliente):
    respuesta = cliente.post(
        "/api/auth/login",
        json={"email": "a@b.c", "password": "x"},
        headers={"Origin": ORIGEN_MALO},
    )

    assert respuesta.status_code == 403


def test_los_get_no_se_ven_afectados(cliente):
    """GET /auth/me con Origin malo: 401 de sesion, no 403 del guard."""
    respuesta = cliente.get("/api/auth/me", headers={"Origin": ORIGEN_MALO})

    assert respuesta.status_code == 401


def test_las_rutas_fuera_de_auth_no_se_ven_afectadas(cliente):
    """El guard es de toda /api/, pero /api/csp-report esta exenta.

    El navegador manda el report de CSP sin cookies ni CORS previo: si el
    guard lo frenara, el reporte se pierde en silencio.
    """
    respuesta = cliente.post(
        "/api/csp-report",
        data=json.dumps({"csp-report": {"document-uri": "https://x"}}),
        content_type="application/csp-report",
        headers={"Origin": ORIGEN_MALO},
    )

    assert respuesta.status_code == 204
