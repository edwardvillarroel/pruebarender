"""Rotacion de refresh atomica, sin falsos positivos entre pestañas.

El reclamo del jti y el INSERT del sucesor van en una sola transaccion: de dos
rotaciones concurrentes por el mismo jti, Postgres deja pasar a una sola. La
perdedora no debe confundirse con un token robado, y un reuso confirmado debe
cerrar solo la sesion comprometida (`familia_id`) en lugar de todas las
sesiones del usuario en todos sus dispositivos.
"""

import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

import pytest

from gateway.application import auth as auth_app
from gateway.infrastructure import repositorios

_USER_ID = uuid.UUID("d213347d-2edf-4df6-9a7e-73c05fdc2918")
_FAMILIA = uuid.UUID("9d1f2a3b-0000-4000-8000-000000000001")
_JTI = "6f7d60ec-0000-4000-8000-000000000000"


def _vigente():
    return datetime.now(timezone.utc) + timedelta(days=1)


class _CursorFalso:
    def __init__(self, db):
        self._db = db
        self.description = None
        self.rowcount = 1

    def __enter__(self):
        return self

    def __exit__(self, *_excepcion):
        return False

    def execute(self, consulta, parametros=()):
        texto = " ".join(consulta.split())
        self._db["consultas"].append((texto, parametros))
        self.description = None
        self._resultado = None
        if "RETURNING user_id" in texto:
            self.description = [("user_id",), ("familia_id",)]
            self._resultado = self._db["reclamo"]
        elif "make_interval" in texto:
            self._resultado = self._db["rotacion_reciente"]
        elif texto.startswith("UPDATE refresh_tokens") and "WHERE user_id =" in texto:
            self._db["nuke"] = True
        elif texto.startswith("UPDATE refresh_tokens") and "WHERE familia_id =" in texto:
            self._db["familia_revocada"] = True
        elif "FROM refresh_tokens" in texto:
            self.description = [
                ("jti",), ("user_id",), ("expira_en",), ("revocado",),
                ("familia_id",),
            ]
            self._resultado = self._db["refresh"]
        elif "FROM usuarios WHERE id" in texto:
            self.description = [
                (campo.strip().rstrip(","),)
                for campo in repositorios._CAMPOS_USUARIO.split(",")
            ]
            self._resultado = self._db["usuario"]

    def fetchone(self):
        return self._resultado


class _ConexionFalsa:
    def __init__(self, db):
        self._db = db

    def cursor(self):
        return _CursorFalso(self._db)

    def commit(self):
        pass

    def rollback(self):
        pass


class _TokensFalsos:
    def crear_par(self, **_kwargs):
        return {"access_token": "access-falso", "refresh_token": "refresh-falso"}


@pytest.fixture
def db(monkeypatch):
    datos = {
        "consultas": [],
        "refresh": None,
        "usuario": None,
        "reclamo": None,
        "rotacion_reciente": None,
        "nuke": False,
        "familia_revocada": False,
    }

    @contextmanager
    def _adquirir_conexion():
        yield _ConexionFalsa(datos)

    monkeypatch.setattr(repositorios, "adquirir_conexion", _adquirir_conexion)
    return datos


def _fila_usuario():
    return (
        _USER_ID,
        "ana@example.cl",
        "hash",
        "Ana",
        "Perez",
        "cliente",
        True,
        "google",
        "sub-123",
        None,
        None,
        False,
        False,
    )


def _consultas(db, *fragmentos):
    return [
        consulta
        for consulta, _ in db["consultas"]
        if all(fragmento in consulta for fragmento in fragmentos)
    ]


def _hubo_revocacion_total(db):
    """La consulta que mata todos los refresh del usuario."""
    return bool(_consultas(db, "UPDATE refresh_tokens", "WHERE user_id ="))


def _hubo_revocacion_de_familia(db):
    """La consulta que cierra solo la sesion (dispositivo) afectado."""
    return bool(_consultas(db, "UPDATE refresh_tokens", "WHERE familia_id ="))


def test_el_reclamo_es_una_sola_sentencia_con_returning(db):
    db["refresh"] = (_JTI, _USER_ID, _vigente(), False, _FAMILIA)
    db["usuario"] = _fila_usuario()
    db["reclamo"] = (_USER_ID, _FAMILIA)

    auth_app.rotar_refresh(_JTI, "203.0.113.7", _TokensFalsos())

    reclamos = _consultas(db, "RETURNING user_id")
    assert len(reclamos) == 1
    assert reclamos[0].startswith("UPDATE refresh_tokens")
    assert "revocado = false" in reclamos[0]
    # El sucesor se inserta en la misma transaccion: quien pierde siempre lo ve.
    assert _consultas(db, "INSERT INTO refresh_tokens")
    assert not _hubo_revocacion_total(db)


def test_si_otra_pestana_gano_no_se_revoca_todo(db):
    """El escenario critico: dos pestañas refrescan a la vez con el mismo jti."""
    db["refresh"] = (_JTI, _USER_ID, _vigente(), False, _FAMILIA)
    db["usuario"] = _fila_usuario()
    db["reclamo"] = None  # gano la otra pestaña
    db["rotacion_reciente"] = (1,)  # y dejo su sucesor hace un momento

    with pytest.raises(auth_app.RotacionConcurrente):
        auth_app.rotar_refresh(_JTI, "203.0.113.7", _TokensFalsos())

    assert not _hubo_revocacion_total(db)
    assert not _hubo_revocacion_de_familia(db)


def test_si_no_hay_rotacion_reciente_es_reuso_y_se_revoca_la_sesion(db):
    db["refresh"] = (_JTI, _USER_ID, _vigente(), False, _FAMILIA)
    db["usuario"] = _fila_usuario()
    db["reclamo"] = None
    db["rotacion_reciente"] = None

    with pytest.raises(auth_app.ReusoDetectado):
        auth_app.rotar_refresh(_JTI, "203.0.113.7", _TokensFalsos())

    assert _hubo_revocacion_de_familia(db)
    # Los otros dispositivos del usuario quedan intactos.
    assert not _hubo_revocacion_total(db)


def test_un_reuso_leido_con_rotacion_reciente_tampoco_revoca_todo(db):
    """La otra pestaña puede haber committeado antes de que leamos la fila."""
    db["refresh"] = (_JTI, _USER_ID, _vigente(), True, _FAMILIA)
    db["rotacion_reciente"] = (1,)

    with pytest.raises(auth_app.RotacionConcurrente):
        auth_app.rotar_refresh(_JTI, "203.0.113.7", _TokensFalsos())

    assert not _hubo_revocacion_total(db)
    assert not _hubo_revocacion_de_familia(db)


def test_un_reuso_leido_sin_rotacion_reciente_revoca_la_sesion(db):
    db["refresh"] = (_JTI, _USER_ID, _vigente(), True, _FAMILIA)
    db["rotacion_reciente"] = None

    with pytest.raises(auth_app.ReusoDetectado):
        auth_app.rotar_refresh(_JTI, "203.0.113.7", _TokensFalsos())

    assert _hubo_revocacion_de_familia(db)
    assert not _hubo_revocacion_total(db)


def test_un_reuso_no_cierra_las_sesiones_de_otro_dispositivo(db):
    """El punto de la familia: matar solo la sesion comprometida."""
    db["refresh"] = (_JTI, _USER_ID, _vigente(), True, _FAMILIA)
    db["rotacion_reciente"] = None

    with pytest.raises(auth_app.ReusoDetectado):
        auth_app.rotar_refresh(_JTI, "203.0.113.7", _TokensFalsos())

    revocaciones = [
        (texto, params)
        for texto, params in db["consultas"]
        if texto.startswith("UPDATE refresh_tokens") and "WHERE familia_id =" in texto
    ]
    assert len(revocaciones) == 1
    assert revocaciones[0][1] == (_FAMILIA,)
    assert not _hubo_revocacion_total(db)


def test_un_login_abre_una_familia_nueva(db):
    """Cada alta sin familia es una sesion propia: no puede revocar a otra."""
    repositorios.guardar_refresh("jti-a", _USER_ID, _vigente(), "1.2.3.4", "nav")
    repositorios.guardar_refresh("jti-b", _USER_ID, _vigente(), "1.2.3.4", "nav")

    altas = [
        params
        for texto, params in db["consultas"]
        if texto.startswith("INSERT INTO refresh_tokens")
    ]
    assert len(altas) == 2
    assert isinstance(altas[0][5], uuid.UUID)
    assert altas[0][5] != altas[1][5]


def test_la_ventana_de_gracia_se_acota_a_la_familia(db):
    """Un login nuevo en otro dispositivo no debe apagar la deteccion de reuso."""
    db["refresh"] = (_JTI, _USER_ID, _vigente(), False, _FAMILIA)
    db["usuario"] = _fila_usuario()
    db["reclamo"] = None
    # Sin sucesor de rotacion reciente en ESTA familia, hay reuso.
    db["rotacion_reciente"] = None

    with pytest.raises(auth_app.ReusoDetectado):
        auth_app.rotar_refresh(_JTI, "203.0.113.7", _TokensFalsos())

    consulta = _consultas(db, "make_interval")[0]
    assert "user_agent = 'rotacion'" in consulta
    assert "familia_id = %s" in consulta
    assert _hubo_revocacion_de_familia(db)
    assert not _hubo_revocacion_total(db)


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


def test_el_endpoint_no_borra_la_cookie_en_rotacion_concurrente(
    cliente, monkeypatch
):
    """Borrarla aca cerraria la sesion buena que acaba de crear la otra pestaña."""
    from gateway.api.routes import auth_routes

    monkeypatch.setattr(auth_routes, "_jti_del_cookie", lambda: _JTI)

    def _concurrente(*_args, **_kwargs):
        raise auth_app.RotacionConcurrente()

    monkeypatch.setattr(auth_routes, "rotar_refresh", _concurrente)

    respuesta = cliente.post("/api/auth/refresh")

    assert respuesta.status_code == 401
    assert respuesta.get_json()["codigo"] == "rotacion_concurrente"
    assert "refresh_token=" not in (respuesta.headers.get("Set-Cookie") or "")


def test_un_reuso_si_borra_la_cookie(cliente, monkeypatch):
    """Contrapartida: el reuso real sigue cerrando la sesion."""
    from gateway.api.routes import auth_routes

    monkeypatch.setattr(auth_routes, "_jti_del_cookie", lambda: _JTI)

    def _reuso(*_args, **_kwargs):
        raise auth_app.ReusoDetectado(str(_USER_ID))

    monkeypatch.setattr(auth_routes, "rotar_refresh", _reuso)

    respuesta = cliente.post("/api/auth/refresh")

    assert respuesta.status_code == 401
    assert "refresh_token=" in (respuesta.headers.get("Set-Cookie") or "")
