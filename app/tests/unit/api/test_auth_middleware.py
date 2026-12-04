

import pytest
from flask import Blueprint, jsonify

from app.api.middleware import auth as auth_middleware
from app.api.middleware.auth import requiere_sesion, rol_requerido, usuario_actual


guard_bp = Blueprint("auth_guards_test", __name__)


@guard_bp.get("/solo-admin")
@requiere_sesion()
@rol_requerido("admin")
def solo_admin():
    return jsonify(ok=True, usuario=usuario_actual())


# Solo rol_requerido, como diseno_routes.py:336 y :653: sin requiere_sesion
# arriba, un secreto invalido llega a la rama de 403 (con usuario en None).
@guard_bp.get("/admin-directo")
@rol_requerido("admin")
def admin_directo():
    return jsonify(ok=True)


@pytest.fixture
def client_guardas(app):
    app.register_blueprint(guard_bp, url_prefix="/api")
    return app.test_client()


CABECERA_ADMIN = {
    "X-User-Id": "11111111-1111-1111-1111-111111111111",
    "X-User-Rol": "admin",
    "X-Internal-Secret": "secreto-interno-test",
}
CABECERA_CLIENTE = {
    "X-User-Id": "11111111-1111-1111-1111-111111111111",
    "X-User-Rol": "cliente",
    "X-Internal-Secret": "secreto-interno-test",
}




def test_solo_admin_sin_sesion_es_401(client_guardas):
    respuesta = client_guardas.get("/api/solo-admin")
    assert respuesta.status_code == 401
    assert respuesta.get_json()["mensaje"] == "Sesión requerida"




def test_solo_admin_con_rol_cliente_es_403(client_guardas):
    respuesta = client_guardas.get("/api/solo-admin", headers=CABECERA_CLIENTE)
    assert respuesta.status_code == 403
    assert respuesta.get_json()["mensaje"] == "No autorizado"


def test_solo_admin_con_rol_admin_es_200(client_guardas):
    respuesta = client_guardas.get("/api/solo-admin", headers=CABECERA_ADMIN)
    assert respuesta.status_code == 200
    assert respuesta.get_json()["ok"] is True




def test_solo_admin_con_secreto_interno_valido_es_200(client_guardas, app):
    app.config["INTERNAL_SECRET"] = "secreto-interno-test"

    respuesta = client_guardas.get(
        "/api/solo-admin",
        headers={
            "X-User-Id": "11111111-1111-1111-1111-111111111111",
            "X-User-Rol": "admin",
            "X-Internal-Secret": "secreto-interno-test",
        },
    )
    assert respuesta.status_code == 200
    assert respuesta.get_json()["ok"] is True


def test_solo_admin_con_secreto_interno_invalido_es_401(client_guardas, app):

    app.config["INTERNAL_SECRET"] = "secreto-interno-test"

    respuesta = client_guardas.get(
        "/api/solo-admin",
        headers={
            "X-User-Id": "11111111-1111-1111-1111-111111111111",
            "X-User-Rol": "admin",
        },
    )
    assert respuesta.status_code == 401
    assert respuesta.get_json()["mensaje"] == "Sesión requerida"


def test_sin_secreto_configurado_es_fail_closed(client_guardas, app):

    app.config["INTERNAL_SECRET"] = ""

    respuesta = client_guardas.get("/api/solo-admin", headers=CABECERA_ADMIN)

    assert respuesta.status_code == 401
    assert respuesta.get_json()["mensaje"] == "Sesión requerida"


def test_secreto_de_igual_longitud_pero_distinto_es_401(client_guardas, app):

    app.config["INTERNAL_SECRET"] = "secreto-interno-test"

    respuesta = client_guardas.get(
        "/api/solo-admin",
        headers={**CABECERA_ADMIN, "X-Internal-Secret": "secreto-interno-tesX"},
    )

    assert respuesta.status_code == 401


def test_compara_el_secreto_con_compare_digest(client_guardas, app, monkeypatch):

    app.config["INTERNAL_SECRET"] = "secreto-interno-test"
    original = auth_middleware.hmac.compare_digest
    llamadas = []

    def espia(recibido, esperado):
        llamadas.append((recibido, esperado))
        return original(recibido, esperado)

    monkeypatch.setattr(auth_middleware.hmac, "compare_digest", espia)

    respuesta = client_guardas.get("/api/solo-admin", headers=CABECERA_ADMIN)

    esperado = (
        "secreto-interno-test".encode("utf-8"),
        "secreto-interno-test".encode("utf-8"),
    )
    assert respuesta.status_code == 200
    assert llamadas
    assert all(llamada == esperado for llamada in llamadas)


# --- Registro de rechazos en logs_seguridad ---


def _evento_registrado(app):
    servicio = app.config["LOG_SEGURIDAD_SERVICE"]
    assert servicio.call_count == 1
    posicionales, keywords = servicio.call_args
    return posicionales[0], keywords


def test_un_rechazo_de_sesion_se_registra_sin_usuario(client_guardas, app):
    respuesta = client_guardas.get("/api/solo-admin")

    assert respuesta.status_code == 401
    evento, keywords = _evento_registrado(app)
    assert evento == "backend_rechazo_sesion"
    # Sin secreto valido la cabecera X-User-Id no es de quien dice ser.
    assert keywords["user_id"] is None
    assert "/api/solo-admin" in keywords["detalle"]


def test_un_rechazo_de_rol_registra_al_usuario_verificado(client_guardas, app):
    respuesta = client_guardas.get("/api/solo-admin", headers=CABECERA_CLIENTE)

    assert respuesta.status_code == 403
    evento, keywords = _evento_registrado(app)
    assert evento == "backend_rechazo_rol"
    assert keywords["user_id"] == CABECERA_CLIENTE["X-User-Id"]
    assert "'cliente'" in keywords["detalle"]


def test_un_rechazo_de_rol_con_secreto_invalido_no_registra_usuario(
    client_guardas, app
):
    # En /api/solo-admin, requiere_sesion (externo) corta antes con 401; la
    # rama de 403 con secreto invalido solo es alcanzable en rutas donde
    # rol_requerido va solo (diseno_routes.py:336/653).
    respuesta = client_guardas.get(
        "/api/admin-directo",
        headers={**CABECERA_CLIENTE, "X-Internal-Secret": "otro-secreto"},
    )

    assert respuesta.status_code == 403
    evento, keywords = _evento_registrado(app)
    assert evento == "backend_rechazo_rol"
    assert keywords["user_id"] is None


def test_un_acceso_autorizado_no_registra_nada(client_guardas, app):
    respuesta = client_guardas.get("/api/solo-admin", headers=CABECERA_ADMIN)

    assert respuesta.status_code == 200
    app.config["LOG_SEGURIDAD_SERVICE"].assert_not_called()


def test_si_la_base_ca_el_rechazo_sigue_siendo_401(client_guardas, app):
    app.config["LOG_SEGURIDAD_SERVICE"].side_effect = RuntimeError("base caida")

    respuesta = client_guardas.get("/api/solo-admin")

    assert respuesta.status_code == 401
    assert respuesta.get_json()["mensaje"] == "Sesión requerida"

