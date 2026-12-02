"""Regresion: psycopg2 devuelve `uuid.UUID` en las columnas `uuid`.

`gateway/infrastructure/pg_pool.py` registra el adaptador de UUID, asi que
`refresh_tokens.user_id` (convertida a `uuid` por `010_auth_fk.sql`) llega como
objeto y no como texto. El repositorio debe aceptar str, UUID y bytes sin
volver a parsear lo que ya es un UUID.

Antes del fix, `buscar_usuario_por_id(registro["user_id"])` hacia
`uuid.UUID(<UUID>)` y `/api/auth/refresh` respondia 500 con
`AttributeError: 'UUID' object has no attribute 'replace'`.
"""

import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

import pytest

from gateway.application import auth as auth_app
from gateway.infrastructure import repositorios

_USER_ID = uuid.UUID("d213347d-2edf-4df6-9a7e-73c05fdc2918")
_FAMILIA = uuid.UUID("9d1f2a3b-0000-4000-8000-000000000001")


class _CursorFalso:
    def __init__(self, db):
        self._db = db
        self.description = None
        self.rowcount = 1
        self._resultado = None

    def __enter__(self):
        return self

    def __exit__(self, *_excepcion):
        return False

    def execute(self, consulta, parametros=()):
        self._db["consultas"].append((" ".join(consulta.split()), parametros))
        texto = " ".join(consulta.split())
        self.description = None
        self._resultado = None
        if "RETURNING user_id" in texto:
            # Reclamo atomico de la rotacion: solo el ganador recibe la fila.
            self.description = [("user_id",), ("familia_id",)]
            self._resultado = self._db["reclamo"]
        elif "make_interval" in texto:
            # Ventana de gracia: ¿dejo la familia un refresh vigente?
            self._resultado = self._db.get("rotacion_reciente")
        elif texto.startswith("UPDATE refresh_tokens") and "WHERE user_id =" in texto:
            # Revocacion total del usuario (la que hay que evitar por accidente).
            self._db["nuke"] = True
        elif texto.startswith("UPDATE refresh_tokens") and "WHERE familia_id =" in texto:
            # Revocacion de una sola sesion: es la que corresponde ante un reuso.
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


class _TokensFalsos:
    def crear_par(self, **_kwargs):
        return {"access_token": "access-falso", "refresh_token": "refresh-falso"}


def test_el_refresh_rota_cuando_user_id_llega_como_uuid(db):
    """Reproduce la traza de produccion: el driver entrega un UUID, no str."""

    db["refresh"] = (
        "6f7d60ec-0000-4000-8000-000000000000",
        _USER_ID,
        datetime.now(timezone.utc) + timedelta(days=1),
        False,
        _FAMILIA,
    )
    db["usuario"] = _fila_usuario()
    # El reclamo atomico devuelve user_id y familia tal cual el driver.
    db["reclamo"] = (_USER_ID, _FAMILIA)

    sesion = auth_app.rotar_refresh(
        "6f7d60ec-0000-4000-8000-000000000000",
        "203.0.113.7",
        _TokensFalsos(),
    )

    assert sesion["access_token"] == "access-falso"
    assert sesion["refresh_token"] == "refresh-falso"
    assert sesion["user"]["id"] == str(_USER_ID)
    assert sesion["user"]["email"] == "ana@example.cl"

    insertos = [
        parametros
        for consulta, parametros in db["consultas"]
        if consulta.startswith("INSERT INTO refresh_tokens")
    ]
    assert len(insertos) == 1
    assert insertos[0][1] == _USER_ID


@pytest.mark.parametrize(
    "valor",
    [
        str(_USER_ID),
        _USER_ID,
        _USER_ID.bytes,
    ],
    ids=["texto", "uuid", "bytes"],
)
def test_buscar_usuario_por_id_acepta_texto_uuid_y_bytes(db, valor):
    db["usuario"] = _fila_usuario()

    usuario = repositorios.buscar_usuario_por_id(valor)

    assert usuario["id"] == str(_USER_ID)
    parametro = db["consultas"][0][1][0]
    assert parametro == _USER_ID
    assert isinstance(parametro, uuid.UUID)


def test_un_texto_que_no_es_uuid_sigue_fallando(db):
    with pytest.raises(ValueError):
        repositorios.buscar_usuario_por_id("no-es-un-uuid")


@pytest.mark.parametrize(
    "funcion, argumentos",
    [
        (repositorios.actualizar_password, ("hash-nuevo",)),
        (repositorios.actualizar_mfa, ("SECRETO", True)),
        (repositorios.guardar_mfa_pendiente, ("SECRETO",)),
        (repositorios.promover_mfa_pendiente, ()),
        (repositorios.vincular_google, ("sub-123",)),
    ],
    ids=[
        "actualizar_password",
        "actualizar_mfa",
        "guardar_mfa_pendiente",
        "promover_mfa_pendiente",
        "vincular_google",
    ],
)
def test_las_escrituras_aceptan_un_uuid(db, funcion, argumentos):
    funcion(_USER_ID, *argumentos)

    consulta, parametros = db["consultas"][-1]
    assert consulta.startswith(("UPDATE", "INSERT"))
    assert parametros[-1] == _USER_ID
