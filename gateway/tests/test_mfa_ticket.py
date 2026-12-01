from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from gateway.application import auth as auth_app
from gateway.infrastructure.token_service import TokenServiceFlaskJWT

USER_ID = str(uuid4())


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


@pytest.fixture
def tokens():
    return TokenServiceFlaskJWT()


def _ticket(tokens):
    return tokens.crear_ticket_mfa(
        user_id=USER_ID, rol="admin", email="ana@example.cl"
    )


def _acceso(tokens):
    return tokens.crear_par(
        user_id=USER_ID,
        rol="admin",
        email="ana@example.cl",
        refresh_jti=str(uuid4()),
        refresh_expira=datetime.now(timezone.utc) + timedelta(days=1),
    )["access_token"]


def _capturar_reenvio(monkeypatch):
    capturado = {}

    def falso_reenviar(ruta, datos_metodo, cabeceras_internas):
        capturado.update(cabeceras_internas)
        return b"{}", 200, {"Content-Type": "application/json; charset=utf-8"}

    monkeypatch.setattr(
        "gateway.api.routes.proxy_routes.reenviar", falso_reenviar
    )
    return capturado


def test_el_ticket_mfa_no_autentica_en_el_proxy(cliente, tokens, monkeypatch):
    capturado = _capturar_reenvio(monkeypatch)

    respuesta = cliente.get(
        "/api/productos",
        headers={"Authorization": f"Bearer {_ticket(tokens)}"},
    )

    assert respuesta.status_code == 200
    assert capturado == {}


def test_el_access_token_sigue_autenticando_en_el_proxy(
    cliente, tokens, monkeypatch
):
    capturado = _capturar_reenvio(monkeypatch)

    respuesta = cliente.get(
        "/api/productos",
        headers={"Authorization": f"Bearer {_acceso(tokens)}"},
    )

    assert respuesta.status_code == 200
    assert capturado == {"X-User-Id": USER_ID, "X-User-Rol": "admin"}


@pytest.mark.parametrize(
    ("metodo", "ruta"),
    [
        ("GET", "/api/auth/me"),
        ("GET", "/api/auth/mfa/configurar"),
        ("POST", "/api/auth/mfa/activar"),
        ("POST", "/api/auth/mfa/desactivar"),
        ("POST", "/api/auth/mfa/codigos-respaldo"),
        ("POST", "/api/auth/cambiar-contrasena"),
    ],
)
def test_el_ticket_mfa_no_entra_a_endpoints_de_sesion(
    cliente, tokens, metodo, ruta
):
    respuesta = cliente.open(
        ruta,
        method=metodo,
        json={},
        headers={"Authorization": f"Bearer {_ticket(tokens)}"},
    )

    assert respuesta.status_code == 401
    assert "MFA" in respuesta.get_json()["mensaje"]


def test_configurar_mfa_deja_el_secreto_pendiente_sin_tocar_el_activo(
    monkeypatch,
):
    pendientes = []

    monkeypatch.setattr(
        auth_app.repositorios,
        "buscar_usuario_por_id",
        lambda user_id: {
            "id": user_id,
            "email": "ana@example.cl",
            "mfa_secret": "secreto-activo",
            "mfa_secret_pendiente": None,
            "mfa_activo": True,
        },
    )
    monkeypatch.setattr(
        auth_app.repositorios,
        "guardar_mfa_pendiente",
        lambda user_id, secreto: pendientes.append((user_id, secreto)),
    )
    monkeypatch.setattr(
        auth_app.repositorios,
        "actualizar_mfa",
        lambda *args, **kwargs: pytest.fail(
            "configurar_mfa no debe tocar el secreto activo ni mfa_activo"
        ),
    )
    monkeypatch.setattr(auth_app.repositorios, "registrar_log", lambda *a, **k: None)

    datos = auth_app.configurar_mfa(USER_ID)

    assert datos["secreto"]
    assert pendientes == [(USER_ID, datos["secreto"])]


def test_activar_mfa_promueve_el_secreto_pendiente(monkeypatch):
    promovidos = []

    monkeypatch.setattr(
        auth_app.repositorios,
        "buscar_usuario_por_id",
        lambda user_id: {
            "id": user_id,
            "email": "ana@example.cl",
            "mfa_secret": None,
            "mfa_secret_pendiente": "secreto-pendiente",
            "mfa_activo": False,
        },
    )
    monkeypatch.setattr(
        auth_app,
        "verificar_totp",
        lambda secreto, codigo: secreto == "secreto-pendiente"
        and codigo == "123456",
    )
    monkeypatch.setattr(
        auth_app.repositorios,
        "promover_mfa_pendiente",
        lambda user_id: promovidos.append(user_id) or True,
    )
    monkeypatch.setattr(
        auth_app.repositorios, "revocar_tokens_de_usuario", lambda user_id: None
    )
    monkeypatch.setattr(
        auth_app.repositorios, "guardar_codigos_respaldo", lambda *a, **k: None
    )
    monkeypatch.setattr(auth_app.repositorios, "registrar_log", lambda *a, **k: None)

    resultado = auth_app.activar_mfa(USER_ID, "123456")

    assert promovidos == [USER_ID]
    assert resultado["codigos_respaldo"]


def test_activar_mfa_sin_secreto_pendiente_falla(monkeypatch):
    monkeypatch.setattr(
        auth_app.repositorios,
        "buscar_usuario_por_id",
        lambda user_id: {
            "id": user_id,
            "email": "ana@example.cl",
            "mfa_secret": "secreto-activo",
            "mfa_secret_pendiente": None,
            "mfa_activo": True,
        },
    )

    with pytest.raises(auth_app.DatosInvalidos):
        auth_app.activar_mfa(USER_ID, "123456")


def test_activar_mfa_si_el_pendiente_ya_no_esta_falla(monkeypatch):
    monkeypatch.setattr(
        auth_app.repositorios,
        "buscar_usuario_por_id",
        lambda user_id: {
            "id": user_id,
            "email": "ana@example.cl",
            "mfa_secret": None,
            "mfa_secret_pendiente": "secreto-pendiente",
            "mfa_activo": False,
        },
    )
    monkeypatch.setattr(
        auth_app, "verificar_totp", lambda secreto, codigo: True
    )
    monkeypatch.setattr(
        auth_app.repositorios, "promover_mfa_pendiente", lambda user_id: False
    )
    monkeypatch.setattr(auth_app.repositorios, "registrar_log", lambda *a, **k: None)

    with pytest.raises(auth_app.CredencialesInvalidas):
        auth_app.activar_mfa(USER_ID, "123456")
