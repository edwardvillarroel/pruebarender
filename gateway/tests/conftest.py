"""Los tests del gateway nunca abren la base real.

`DATABASE_URL` (pg_pool.py:22) apunta a la base del entorno: en desarrollo es
Supabase. Cualquier `registrar_log`, `buscar_refresh` o `guardar_refresh` que no
este stubbeado escribiria o leeria ahi. Este fixture autouse deja
`repositorios.adquirir_conexion` inutilizable; los tests que necesitan datos la
reemplazan con su propio `monkeypatch` (ver test_rotacion_concurrente.py y
test_repositorios_uuid.py), que se aplica despues y pisa este.

Los caminos de rechazo loguean con `registrar_log_seguro`, que traga la
excepcion: un test que dispare un rechazo sin stubpear sigue pasando, y uno que
llegue a `registrar_log` a secas falla aca con un mensaje claro.
"""

from contextlib import contextmanager

import pytest

from gateway.infrastructure import repositorios


@pytest.fixture(autouse=True)
def _sin_base_real(monkeypatch):
    @contextmanager
    def _bloqueada():
        raise RuntimeError("los tests del gateway no usan la base real")
        yield

    monkeypatch.setattr(repositorios, "adquirir_conexion", _bloqueada)
