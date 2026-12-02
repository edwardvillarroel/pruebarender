import contextlib

import pytest

from gateway.infrastructure import esquema


class _Cursor:
    def __init__(self, conexion):
        self._conexion = conexion
        self._filas: list[tuple[str]] = []

    def execute(self, sql, params=None):
        if "information_schema.tables" in sql:
            self._filas = [(t,) for t in self._conexion.tablas]
        elif "table_name = 'refresh_tokens'" in sql:
            self._filas = [(c,) for c in self._conexion.columnas_refresh]
        elif "information_schema.columns" in sql:
            self._filas = [(c,) for c in self._conexion.columnas]
        elif "pg_indexes" in sql:
            self._filas = [(i,) for i in self._conexion.indices]

    def fetchall(self):
        return self._filas

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class _Conexion:
    def __init__(self, tablas=None, columnas=None, columnas_refresh=None, indices=None):
        self.tablas = list(esquema._TABLAS_REQUERIDAS) if tablas is None else tablas
        self.columnas = (
            list(esquema._COLUMNAS_USUARIOS) if columnas is None else columnas
        )
        self.columnas_refresh = (
            list(esquema._COLUMNAS_REFRESH_TOKENS)
            if columnas_refresh is None
            else columnas_refresh
        )
        self.indices = list(esquema._INDICES_REQUERIDOS) if indices is None else indices

    def cursor(self):
        return _Cursor(self)


def _inyectar(monkeypatch, conexion):
    @contextlib.contextmanager
    def _falsa():
        yield conexion

    monkeypatch.setattr(esquema, "adquirir_conexion", _falsa)


def test_un_esquema_completo_pasa(monkeypatch):
    _inyectar(monkeypatch, _Conexion())

    esquema.verificar_esquema()


def test_una_tabla_faltante_falla_con_instruccion_de_migrar(monkeypatch):
    _inyectar(monkeypatch, _Conexion(tablas=[]))

    with pytest.raises(RuntimeError, match="aplicar_migraciones_postgres"):
        esquema.verificar_esquema()


def test_una_columna_faltante_se_reporta(monkeypatch):
    _inyectar(
        monkeypatch,
        _Conexion(columnas=[c for c in esquema._COLUMNAS_USUARIOS if c != "mfa_activo"]),
    )

    with pytest.raises(RuntimeError, match=r"usuarios\.mfa_activo"):
        esquema.verificar_esquema()


def test_un_indice_faltante_se_reporta(monkeypatch):
    _inyectar(monkeypatch, _Conexion(indices=[]))

    with pytest.raises(RuntimeError, match="bloqueos_login_clave_tipo_uq"):
        esquema.verificar_esquema()


def test_falta_la_familia_de_los_refresh_y_el_gateway_no_arranca(monkeypatch):
    """El deploy no puede adelantarse a la migracion 016 sin que se note."""
    _inyectar(monkeypatch, _Conexion(columnas_refresh=[]))

    with pytest.raises(RuntimeError, match=r"refresh_tokens\.familia_id"):
        esquema.verificar_esquema()
