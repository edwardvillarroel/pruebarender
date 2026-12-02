from __future__ import annotations

from gateway.infrastructure.pg_pool import adquirir_conexion

# Lo que el gateway necesita para autenticar: si falta algo, es mejor fallar
# al arrancar que descubrirlo con un 500 en el primer login.
_TABLAS_REQUERIDAS = (
    "refresh_tokens",
    "logs_seguridad",
    "codigos_verificacion",
    "bloqueos_login",
    "codigos_respaldo",
)

_COLUMNAS_USUARIOS = (
    "auth_provider",
    "google_sub",
    "mfa_secret",
    "mfa_secret_pendiente",
    "mfa_activo",
    "password_configurada",
    "eliminado_en",
)

# Sin esto el gateway arranca aunque le falte la familia: el esquema solo
# miraba `usuarios`, asi que un deploy adelantado a la migracion reventaria
# `/auth/refresh` con un 500 para todos los usuarios sin ningun aviso al
# arrancar.
_COLUMNAS_REFRESH_TOKENS = ("familia_id",)

_INDICES_REQUERIDOS = ("bloqueos_login_clave_tipo_uq",)


def verificar_esquema() -> None:
    """Falla temprano si la base no tiene el esquema que el gateway espera.

    El gateway ya no crea ni altera tablas en runtime: `migrations/postgres/`
    es el único camino para evolucionar el esquema. Esta función solo lee el
    catálogo (`information_schema`/`pg_indexes`) y levanta un error accionable
    si falta una tabla, una columna o el índice que usa el login.
    """
    faltantes: list[str] = []

    with adquirir_conexion() as conexion, conexion.cursor() as cursor:
        cursor.execute(
            """
            SELECT table_name
            FROM information_schema.tables
            WHERE table_schema = current_schema()
            """
        )
        tablas = {fila[0] for fila in cursor.fetchall()}
        faltantes += [
            f"tabla {tabla}" for tabla in _TABLAS_REQUERIDAS if tabla not in tablas
        ]

        cursor.execute(
            """
            SELECT column_name
            FROM information_schema.columns
            WHERE table_schema = current_schema() AND table_name = 'usuarios'
            """
        )
        columnas = {fila[0] for fila in cursor.fetchall()}
        faltantes += [
            f"columna usuarios.{columna}"
            for columna in _COLUMNAS_USUARIOS
            if columna not in columnas
        ]

        cursor.execute(
            """
            SELECT column_name
            FROM information_schema.columns
            WHERE table_schema = current_schema() AND table_name = 'refresh_tokens'
            """
        )
        columnas_refresh = {fila[0] for fila in cursor.fetchall()}
        faltantes += [
            f"columna refresh_tokens.{columna}"
            for columna in _COLUMNAS_REFRESH_TOKENS
            if columna not in columnas_refresh
        ]

        cursor.execute(
            "SELECT indexname FROM pg_indexes WHERE schemaname = current_schema()"
        )
        indices = {fila[0] for fila in cursor.fetchall()}
        faltantes += [
            f"índice {indice}"
            for indice in _INDICES_REQUERIDOS
            if indice not in indices
        ]

    if faltantes:
        raise RuntimeError(
            "Esquema incompleto: falta "
            + ", ".join(faltantes)
            + ". Aplicá migrations/postgres/ con "
            "'python aplicar_migraciones_postgres.py' antes de arrancar el gateway."
        )
