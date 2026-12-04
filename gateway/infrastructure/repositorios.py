

import logging
import uuid

from gateway.infrastructure.pg_pool import adquirir_conexion

_log = logging.getLogger("gateway")

_CAMPOS_USUARIO = (
    "id, email, password_hash, nombre, apellido, rol, activo, "
    "auth_provider, google_sub, mfa_secret, mfa_secret_pendiente, "
    "mfa_activo, password_configurada"
)


def _uuid_a_texto(valor):
    if valor is None:
        return None
    if isinstance(valor, bytes):
        return str(uuid.UUID(bytes=valor))
    return str(valor)


def _a_uuid(valor):
    """Normaliza a `uuid.UUID` lo que llega desde capas de arriba.

    psycopg2 ya devuelve `uuid.UUID` para las columnas `uuid` (ver
    `pg_pool.register_uuid`), asi que `refresh_tokens.user_id` puede entrar aca
    como objeto y no como texto; `uuid.UUID(<UUID>)` revienta con
    AttributeError. Se aceptan str, UUID y bytes(16).
    """
    if isinstance(valor, uuid.UUID):
        return valor
    if isinstance(valor, bytes):
        return uuid.UUID(bytes=valor)
    return uuid.UUID(str(valor))


def _fila_a_usuario(fila, descripcion):
    if fila is None:
        return None
    columnas = [d[0].lower() for d in descripcion]
    usuario = dict(zip(columnas, fila))
    usuario["id"] = _uuid_a_texto(usuario["id"])
    usuario["mfa_activo"] = bool(usuario.get("mfa_activo"))
    usuario["password_configurada"] = bool(usuario.get("password_configurada", True))
    return usuario


def buscar_usuario_por_email(email):
    with adquirir_conexion() as conexion:
        with conexion.cursor() as cursor:
            cursor.execute(
                f"SELECT {_CAMPOS_USUARIO} FROM usuarios WHERE LOWER(email) = LOWER(%s)",
                (email,),
            )
            return _fila_a_usuario(cursor.fetchone(), cursor.description)


def buscar_usuario_por_id(user_id):
    with adquirir_conexion() as conexion:
        with conexion.cursor() as cursor:
            cursor.execute(
                f"SELECT {_CAMPOS_USUARIO} FROM usuarios WHERE id = %s",
                (_a_uuid(user_id),),
            )
            return _fila_a_usuario(cursor.fetchone(), cursor.description)


def crear_usuario(email, password_hash, nombre, apellido, telefono, rol="cliente"):
    nuevo_id = uuid.uuid4()
    with adquirir_conexion() as conexion:
        with conexion.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO usuarios
                    (id, email, password_hash, nombre, apellido, telefono, rol, activo, creado_en)
                VALUES
                    (%s, %s, %s, %s, %s, %s, %s, true, now())
                """,
                (
                    nuevo_id, email, password_hash, nombre, apellido,
                    telefono, rol,
                ),
            )
    return {
        "id": str(nuevo_id),
        "email": email,
        "nombre": nombre,
        "apellido": apellido,
        "rol": rol,
    }


def actualizar_password(user_id, password_hash):
    with adquirir_conexion() as conexion:
        with conexion.cursor() as cursor:
            cursor.execute(
                "UPDATE usuarios SET password_hash = %s, password_configurada = true WHERE id = %s",
                (password_hash, _a_uuid(user_id)),
            )


def guardar_refresh(jti, user_id, expira_en, ip, user_agent, familia_id=None):
    """Alta de un refresh. Si no se pasa familia, abre una sesion nueva.

    Es lo que hace un login: los refresh de un dispositivo no pueden revocar a
    los de otro, asi que cada alta arranca con su propia familia salvo que la
    rotacion pase la heredada.
    """
    familia = familia_id if familia_id is not None else uuid.uuid4()
    with adquirir_conexion() as conexion:
        with conexion.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO refresh_tokens
                    (jti, user_id, expira_en, revocado, ip, user_agent, familia_id)
                VALUES (%s, %s, %s, false, %s, %s, %s)
                """,
                (jti, user_id, expira_en, ip, user_agent, familia),
            )


def buscar_refresh(jti):
    with adquirir_conexion() as conexion:
        with conexion.cursor() as cursor:
            cursor.execute(
                """
                SELECT jti, user_id, expira_en, revocado, familia_id
                FROM refresh_tokens
                WHERE jti = %s
                """,
                (jti,),
            )
            fila = cursor.fetchone()
            if fila is None:
                return None
            columnas = [d[0].lower() for d in cursor.description]
            registro = dict(zip(columnas, fila))
            registro["revocado"] = bool(registro["revocado"])
            return registro


def revocar_refresh(jti):
    with adquirir_conexion() as conexion:
        with conexion.cursor() as cursor:
            cursor.execute(
                "UPDATE refresh_tokens SET revocado = true WHERE jti = %s",
                (jti,),
            )


def revocar_tokens_de_usuario(user_id):
    with adquirir_conexion() as conexion:
        with conexion.cursor() as cursor:
            cursor.execute(
                "UPDATE refresh_tokens SET revocado = true WHERE user_id = %s",
                (user_id,),
            )


def revocar_familia(familia_id):
    """Cierra una sesion (todos los refresh de un mismo login/dispositivo)."""
    with adquirir_conexion() as conexion:
        with conexion.cursor() as cursor:
            cursor.execute(
                "UPDATE refresh_tokens SET revocado = true WHERE familia_id = %s",
                (familia_id,),
            )


def reclamar_rotacion(jti, nuevo_jti, expira_en, ip, user_agent="rotacion"):
    """Reclama el jti y guarda su sucesor en una sola transaccion.

    El UPDATE con `revocado = false` es el reclamo: de dos rotaciones
    concurrentes por el mismo jti, Postgres deja pasar a una sola y la otra
    recibe None. El INSERT del sucesor corre en la misma transaccion para que
    quien pierde siempre observe el sucesor ya confirmado, sin ventana entre
    "reclamado" y "reponido". Si el INSERT falla, se revierte el reclamo junto
    con el, asi que nunca queda un jti consumido sin sucesor.

    La familia se toma del `RETURNING`, no de la capa de arriba: el sucesor
    hereda la sesion del reclamado en la misma sentencia, sin posibilidad de
    desincronizarse.

    Devuelve (user_id, familia_id) reclamados, o None si otro gano primero.
    """
    with adquirir_conexion() as conexion:
        with conexion.cursor() as cursor:
            cursor.execute(
                """
                UPDATE refresh_tokens
                   SET revocado = true
                 WHERE jti = %s
                   AND revocado = false
                   AND expira_en > now()
                RETURNING user_id, familia_id
                """,
                (jti,),
            )
            fila = cursor.fetchone()
            if fila is None:
                return None
            user_id, familia_id = fila
            cursor.execute(
                """
                INSERT INTO refresh_tokens
                    (jti, user_id, expira_en, revocado, ip, user_agent, familia_id)
                VALUES (%s, %s, %s, false, %s, %s, %s)
                """,
                (nuevo_jti, user_id, expira_en, ip, user_agent, familia_id),
            )
            return user_id, familia_id


def rotacion_reciente(familia_id, segundos=10):
    """True si hace menos de `segundos` que esta familia dejo un refresh vigente.

    Es lo que separa un reuso real (token robado, la victima quieta) de una
    rotacion concurrente legitima (dos pestañas del mismo navegador). Se acota
    a la familia: un login nuevo en otro dispositivo no puede apagar la
    deteccion de reuso de esta sesion.
    """
    with adquirir_conexion() as conexion:
        with conexion.cursor() as cursor:
            cursor.execute(
                """
                SELECT 1
                FROM refresh_tokens
                 WHERE familia_id = %s
                   AND revocado = false
                   AND user_agent = 'rotacion'
                   AND creado_en > now() - make_interval(secs => %s)
                 LIMIT 1
                """,
                (familia_id, segundos),
            )
            return cursor.fetchone() is not None


def registrar_log(evento, user_id, ip, detalle):
    with adquirir_conexion() as conexion:
        with conexion.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO logs_seguridad (evento, user_id, ip, detalle)
                VALUES (%s, %s, %s, %s)
                """,
                (evento, user_id, ip, detalle),
            )


def registrar_log_seguro(evento, user_id, ip, detalle):
    """Como `registrar_log`, pero nunca propaga.

    Va en los caminos de rechazo (cookie ilegible, jti desconocido, access
    token invalido): si la base esta caida o lenta, el evento se pierde pero
    la respuesta de seguridad sigue siendo un 401 y no un 500.
    """
    try:
        registrar_log(evento, user_id, ip, detalle)
    except Exception:
        _log.warning(
            "No se pudo registrar %r en logs_seguridad", evento, exc_info=True
        )


def guardar_codigo(email, codigo_hash, expira_en):
    with adquirir_conexion() as conexion:
        with conexion.cursor() as cursor:
            cursor.execute(
                "DELETE FROM codigos_verificacion WHERE LOWER(email) = LOWER(%s) AND usado = false",
                (email,),
            )
            cursor.execute(
                """
                INSERT INTO codigos_verificacion (email, codigo_hash, expira_en)
                VALUES (%s, %s, %s)
                """,
                (email, codigo_hash, expira_en),
            )


def buscar_codigo(email):
    with adquirir_conexion() as conexion:
        with conexion.cursor() as cursor:
            cursor.execute(
                """
                SELECT id, email, codigo_hash, expira_en, usado
                FROM codigos_verificacion
                WHERE LOWER(email) = LOWER(%s) AND usado = false
                ORDER BY creado_en DESC
                """,
                (email,),
            )
            fila = cursor.fetchone()
            if fila is None:
                return None
            columnas = [d[0].lower() for d in cursor.description]
            registro = dict(zip(columnas, fila))
            registro["usado"] = bool(registro["usado"])
            return registro


def consumir_codigo(codigo_id):
    """Marca el codigo como usado en una sola sentencia atomica.

    Devuelve True solo si esta llamada fue la que lo consumio. Entre
    `buscar_codigo` y este UPDATE hay una ventana; si dos intentos compiten por
    el mismo codigo, el UPDATE con `usado = false` deja pasar a uno solo y el
    otro recibe False. La expiracion se evalua en la misma sentencia para que no
    haya ventana entre "esta vigente" y "marcar usado".
    """
    with adquirir_conexion() as conexion:
        with conexion.cursor() as cursor:
            cursor.execute(
                """
                UPDATE codigos_verificacion
                   SET usado = true
                 WHERE id = %s
                   AND usado = false
                   AND expira_en > now()
                RETURNING id
                """,
                (codigo_id,),
            )
            return cursor.fetchone() is not None


def buscar_bloqueo(clave, tipo):
    with adquirir_conexion() as conexion:
        with conexion.cursor() as cursor:
            cursor.execute(
                """
                SELECT clave, tipo, fallos, nivel, bloqueo_hasta
                FROM bloqueos_login
                WHERE LOWER(clave) = LOWER(%s) AND tipo = %s
                """,
                (clave, tipo),
            )
            fila = cursor.fetchone()
            if fila is None:
                return None
            columnas = [d[0].lower() for d in cursor.description]
            return dict(zip(columnas, fila))


def guardar_o_actualizar_bloqueo(clave, tipo, fallos, nivel, bloqueo_hasta):

    with adquirir_conexion() as conexion:
        with conexion.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO bloqueos_login
                    (clave, tipo, fallos, nivel, bloqueo_hasta, actualizado_en)
                VALUES (%s, %s, %s, %s, %s, now())
                ON CONFLICT (lower(clave), tipo) DO UPDATE
                SET fallos = EXCLUDED.fallos,
                    nivel = EXCLUDED.nivel,
                    bloqueo_hasta = EXCLUDED.bloqueo_hasta,
                    actualizado_en = now()
                """,
                (clave, tipo, fallos, nivel, bloqueo_hasta),
            )


def limpiar_bloqueo(clave, tipo):
    with adquirir_conexion() as conexion:
        with conexion.cursor() as cursor:
            cursor.execute(
                "DELETE FROM bloqueos_login WHERE LOWER(clave) = LOWER(%s) AND tipo = %s",
                (clave, tipo),
            )


def guardar_codigos_respaldo(user_id, codigos_hash):
    with adquirir_conexion() as conexion:
        with conexion.cursor() as cursor:
            cursor.execute(
                "DELETE FROM codigos_respaldo WHERE user_id = %s",
                (user_id,),
            )
            for codigo_hash in codigos_hash:
                cursor.execute(
                    """
                    INSERT INTO codigos_respaldo (user_id, codigo_hash)
                    VALUES (%s, %s)
                    """,
                    (user_id, codigo_hash),
                )


def buscar_codigo_respaldo_activo(user_id):
    with adquirir_conexion() as conexion:
        with conexion.cursor() as cursor:
            cursor.execute(
                """
                SELECT id, user_id, codigo_hash
                FROM codigos_respaldo
                WHERE user_id = %s AND usado = false
                ORDER BY id
                """,
                (user_id,),
            )
            filas = cursor.fetchall()
            if not filas:
                return []
            columnas = [d[0].lower() for d in cursor.description]
            return [dict(zip(columnas, fila)) for fila in filas]


def marcar_codigo_respaldo_usado(codigo_id):
    with adquirir_conexion() as conexion:
        with conexion.cursor() as cursor:
            cursor.execute(
                "UPDATE codigos_respaldo SET usado = true WHERE id = %s",
                (codigo_id,),
            )


def actualizar_mfa(user_id, mfa_secret, mfa_activo):
    with adquirir_conexion() as conexion:
        with conexion.cursor() as cursor:
            cursor.execute(
                """
                UPDATE usuarios
                SET mfa_secret = %s,
                    mfa_activo = %s,
                    mfa_secret_pendiente = NULL
                WHERE id = %s
                """,
                (mfa_secret, bool(mfa_activo), _a_uuid(user_id)),
            )


def guardar_mfa_pendiente(user_id, mfa_secret):
    """Deja un secreto en verificacion sin tocar el secreto activo."""

    with adquirir_conexion() as conexion:
        with conexion.cursor() as cursor:
            cursor.execute(
                "UPDATE usuarios SET mfa_secret_pendiente = %s WHERE id = %s",
                (mfa_secret, _a_uuid(user_id)),
            )


def promover_mfa_pendiente(user_id):
    """Promueve el secreto pendiente recien despues de verificar el TOTP."""

    with adquirir_conexion() as conexion:
        with conexion.cursor() as cursor:
            cursor.execute(
                """
                UPDATE usuarios
                SET mfa_secret = mfa_secret_pendiente,
                    mfa_secret_pendiente = NULL,
                    mfa_activo = true
                WHERE id = %s AND mfa_secret_pendiente IS NOT NULL
                """,
                (_a_uuid(user_id),),
            )
            return cursor.rowcount > 0


def buscar_usuario_por_google_sub(google_sub):
    with adquirir_conexion() as conexion:
        with conexion.cursor() as cursor:
            cursor.execute(
                f"SELECT {_CAMPOS_USUARIO} FROM usuarios WHERE google_sub = %s",
                (google_sub,),
            )
            return _fila_a_usuario(cursor.fetchone(), cursor.description)


def vincular_google(user_id, google_sub):
    with adquirir_conexion() as conexion:
        with conexion.cursor() as cursor:
            cursor.execute(
                """
                UPDATE usuarios
                SET google_sub = %s
                WHERE id = %s
                """,
                (google_sub, _a_uuid(user_id)),
            )


def crear_usuario_google(email, google_sub, nombre, apellido, password_hash):
    nuevo_id = uuid.uuid4()
    with adquirir_conexion() as conexion:
        with conexion.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO usuarios
                    (id, email, password_hash, nombre, apellido, rol, activo,
                     auth_provider, google_sub, creado_en, password_configurada)
                VALUES
                    (%s, %s, %s, %s, %s, 'cliente', true,
                     'google', %s, now(), false)
                """,
                (nuevo_id, email, password_hash, nombre, apellido, google_sub),
            )
    return {
        "id": str(nuevo_id),
        "email": email,
        "nombre": nombre,
        "apellido": apellido,
        "rol": "cliente",
    }