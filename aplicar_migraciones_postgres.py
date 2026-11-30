"""Aplica las migraciones SQL de `migrations/postgres/`.

No hay Alembic en este proyecto. El esquema se versiona con SQL plano y este
runner es el unico camino oficial para aplicarlo.

Modelo de trabajo
-----------------
- `000_esquema.sql` es el baseline: un `pg_dump --schema-only` del esquema real.
  Se aplica solo sobre una base vacia.
- `baseline_absorbidas.txt` lista los archivos historicos cuyos efectos ya estan
  dentro del baseline. En una base vacia se marcan como aplicados sin ejecutar,
  porque el baseline ya los contiene.
- Los archivos nuevos van con prefijo numerico (`010_`, `020_`, ...) y se aplican
  en orden. Los archivos sin prefijo numerico van despues, por nombre.
- `migrations/supabase/` guarda lo que depende de Supabase (Storage, ACLs de
  `anon`/`authenticated`). Se aplica solo si la base tiene el esquema `storage`,
  asi que en un Postgres limpio se omite sin romper nada.
- Cada archivo corre en su propia transaccion y queda anotado en
  `migraciones_aplicadas`.

Uso
---
    python aplicar_migraciones_postgres.py --listar
    python aplicar_migraciones_postgres.py --check
    python aplicar_migraciones_postgres.py --baseline
    python aplicar_migraciones_postgres.py
    python aplicar_migraciones_postgres.py --archivo 010_auth_fk.sql
    python aplicar_migraciones_postgres.py --solo-test

`--baseline` NO ejecuta SQL: marca una base que ya existe como si tuviera el
baseline y todos los archivos absorbidos. Usalo una sola vez por base, y solo si
su esquema coincide con `000_esquema.sql`.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

RAIZ = Path(__file__).resolve().parent
CARPETA_MIGRACIONES = RAIZ / "migrations" / "postgres"
CARPETA_SUPABASE = RAIZ / "migrations" / "supabase"
CARPETA_LEGACY = RAIZ / "migrations" / "legacy"

BASELINE = "000_esquema.sql"
MANIFIESTO = CARPETA_MIGRACIONES / "baseline_absorbidas.txt"

LEDGER = """
CREATE TABLE IF NOT EXISTS migraciones_aplicadas (
    archivo     varchar(120) PRIMARY KEY,
    aplicado_en timestamptz NOT NULL DEFAULT now()
)
"""


def _cargar_env() -> None:
    """Lee el `.env` a mano con `setdefault`, para no pisar variables del shell."""
    env = RAIZ / ".env"
    if not env.exists():
        print(f"No existe {env}: la BD sale de las variables de entorno.")
        return
    for linea in env.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        clave, _, valor = linea.partition("=")
        os.environ.setdefault(clave.strip(), valor.strip().strip("'\""))


def _url_enmascarada(url: str) -> str:
    """Muestra a que base se va a conectar sin soltar la clave."""
    partes = urlsplit(url)
    if not partes.password:
        return url
    return urlunsplit(
        (
            partes.scheme,
            f"{partes.username or ''}:***@{partes.netloc.split('@')[-1]}",
            partes.path,
            partes.query,
            partes.fragment,
        )
    )


def _absorbidas() -> list[str]:
    if not MANIFIESTO.exists():
        return []
    nombres = []
    for linea in MANIFIESTO.read_text(encoding="utf-8-sig").splitlines():
        linea = linea.strip().lstrip("\ufeff")
        if linea and not linea.startswith("#"):
            nombres.append(linea)
    return nombres


def _orden(archivo: Path) -> tuple[int, int, str]:
    coincidencia = re.match(r"^(\d{3})_", archivo.name)
    if coincidencia:
        return (0, int(coincidencia.group(1)), archivo.name)
    return (1, 0, archivo.name)


def _activas() -> list[Path]:
    archivos = [
        archivo
        for archivo in CARPETA_MIGRACIONES.glob("*.sql")
        if archivo.name != BASELINE
    ]
    return sorted(archivos, key=_orden)


def _supabase_activas() -> list[Path]:
    """SQL especifico de Supabase (Storage, ACLs): necesita el esquema storage."""
    if not CARPETA_SUPABASE.exists():
        return []
    return sorted(CARPETA_SUPABASE.glob("*.sql"), key=lambda a: a.name)


def _existe_en_disco(nombre: str) -> bool:
    return (
        (CARPETA_MIGRACIONES / nombre).exists()
        or (CARPETA_SUPABASE / nombre).exists()
        or (CARPETA_LEGACY / nombre).exists()
    )


def _leer_ledger(cur) -> set[str]:
    cur.execute("SELECT to_regclass('public.migraciones_aplicadas')")
    if cur.fetchone()[0] is None:
        return set()
    cur.execute("SELECT archivo FROM migraciones_aplicadas")
    return {fila[0] for fila in cur.fetchall()}


def _marcar(cur, nombres: list[str]) -> None:
    for nombre in nombres:
        cur.execute(
            "INSERT INTO migraciones_aplicadas (archivo) VALUES (%s) "
            "ON CONFLICT (archivo) DO NOTHING",
            (nombre,),
        )


def _aplicar(conexion, cur, archivos: list[Path], aplicados: set[str]) -> int:
    """Aplica cada archivo en su propia transaccion. Devuelve 0 o 1."""
    for archivo in archivos:
        print(f"-> {archivo.name} ... ", end="", flush=True)
        try:
            cur.execute(archivo.read_text(encoding="utf-8-sig"))
            _marcar(cur, [archivo.name])
            conexion.commit()
        except Exception as exc:  # noqa: BLE001 - se reporta y se corta
            conexion.rollback()
            print("FALLO")
            print(f"   {type(exc).__name__}: {exc}", file=sys.stderr)
            print(
                f"\n   {archivo.name} NO quedo aplicada. Las anteriores si.\n"
                "   Revisar el error antes de volver a correr.",
                file=sys.stderr,
            )
            return 1
        print("ok")
        aplicados.add(archivo.name)
    return 0


def _main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(line_buffering=True)

    parser = argparse.ArgumentParser(
        description="Aplica las migraciones SQL de migrations/postgres/.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--listar", action="store_true", help="Muestra el plan y sale.")
    parser.add_argument(
        "--check",
        action="store_true",
        help="Falla si hay archivos sin aplicar o el ledger apunta a archivos inexistentes.",
    )
    parser.add_argument(
        "--baseline",
        action="store_true",
        help="Marca una base existente como baselinada, sin ejecutar SQL.",
    )
    parser.add_argument(
        "--archivo", help="Aplica solo este archivo (por nombre, sin ruta)."
    )
    parser.add_argument(
        "--solo-test",
        action="store_true",
        help="Usa TEST_DATABASE_URL en vez de la base de desarrollo.",
    )
    args = parser.parse_args()

    _cargar_env()

    variable = "TEST_DATABASE_URL" if args.solo_test else "DATABASE_URL"
    url = os.environ.get(variable)
    if not url:
        print(f"Falta {variable} en el entorno.", file=sys.stderr)
        return 1

    import psycopg2

    print("Base destino:", _url_enmascarada(url))

    conexion = psycopg2.connect(url)
    try:
        conexion.autocommit = False
        cur = conexion.cursor()

        absorbidas = _absorbidas()
        aplicados = _leer_ledger(cur)
        cur.execute("SELECT to_regclass('public.usuarios')")
        hay_tablas = cur.fetchone()[0] is not None

        activas = _activas()
        supabase_detectadas = _supabase_activas()
        cur.execute("SELECT to_regclass('storage.objects')")
        hay_storage = cur.fetchone()[0] is not None
        de_supabase = supabase_detectadas if hay_storage else []

        if args.archivo:
            objetivo = CARPETA_MIGRACIONES / args.archivo
            if not objetivo.exists():
                objetivo = CARPETA_SUPABASE / args.archivo
            if not objetivo.exists():
                print(
                    f"No existe {args.archivo} en migrations/postgres/ "
                    "ni en migrations/supabase/",
                    file=sys.stderr,
                )
                return 1
            if objetivo.parent == CARPETA_SUPABASE:
                activas, de_supabase = [], [objetivo]
            else:
                activas, de_supabase = [objetivo], []

        plan = [*activas, *de_supabase]

        if args.check:
            sin_aplicar = [a.name for a in plan if a.name not in aplicados]
            huerfanas = sorted(
                nombre
                for nombre in aplicados
                if nombre != BASELINE and not _existe_en_disco(nombre)
            )
            baseline_faltante = BASELINE not in aplicados
            for nombre in sin_aplicar:
                print(f"  [pendiente] {nombre}")
            for nombre in huerfanas:
                print(f"  [ledger sin archivo] {nombre}")
            if baseline_faltante:
                print(f"  [pendiente] {BASELINE}")
            if sin_aplicar or huerfanas or baseline_faltante:
                print("\nCHECK: hay deriva entre el disco y la base.", file=sys.stderr)
                return 1
            print(f"CHECK ok: {len(aplicados)} archivos aplicados, nada pendiente.")
            return 0

        print()
        for archivo in plan:
            marca = "ya aplicada" if archivo.name in aplicados else "PENDIENTE"
            lineas = len(archivo.read_text(encoding="utf-8").splitlines())
            etiqueta = "  (supabase)" if archivo.parent == CARPETA_SUPABASE else ""
            print(f"  [{marca:11}] {archivo.name}{etiqueta}  ({lineas} lineas)")

        if supabase_detectadas and not hay_storage:
            print(
                "  (omitidas las migraciones de Supabase: esta base no tiene "
                "el esquema storage)"
            )

        if args.listar:
            if not hay_tablas:
                print(f"\nBase vacia: se aplicaria {BASELINE} y luego lo pendiente.")
            elif BASELINE not in aplicados:
                print(
                    "\nBase existente sin baseline. Correr --baseline si el esquema "
                    "coincide con 000_esquema.sql."
                )
            return 0

        if args.baseline:
            if not hay_tablas:
                print(
                    "\n--baseline no aplica: la base esta vacia. "
                    "Corré el runner sin flags para crear todo.",
                    file=sys.stderr,
                )
                return 1
            cur.execute(LEDGER)
            _marcar(cur, [BASELINE, *absorbidas])
            conexion.commit()
            print(
                f"\nBase marcada como baselinada: {BASELINE} + "
                f"{len(absorbidas)} archivos absorbidos."
            )
            return 0

        if hay_tablas and BASELINE not in aplicados:
            print(
                "\nLa base ya tiene tablas pero no esta baselinada. Si su esquema "
                "coincide con 000_esquema.sql, corré:\n"
                "    python aplicar_migraciones_postgres.py --baseline\n"
                "Si no coincide, no sigas: revisá la deriva primero.",
                file=sys.stderr,
            )
            return 1

        if not hay_tablas:
            print(f"\n-> {BASELINE} (base vacia) ... ", end="", flush=True)
            try:
                cur.execute((CARPETA_MIGRACIONES / BASELINE).read_text(encoding="utf-8-sig"))
                cur.execute(LEDGER)
                _marcar(cur, [BASELINE, *absorbidas])
                conexion.commit()
            except Exception as exc:  # noqa: BLE001 - se reporta y se corta
                conexion.rollback()
                print("FALLO")
                print(f"   {type(exc).__name__}: {exc}", file=sys.stderr)
                return 1
            print("ok")
            aplicados = _leer_ledger(cur)

        pendientes = [a for a in plan if a.name not in aplicados]
        if not pendientes:
            print("Nada pendiente.")
        else:
            codigo = _aplicar(conexion, cur, pendientes, aplicados)
            if codigo:
                return codigo
        cur.close()
    finally:
        conexion.close()

    return 0


if __name__ == "__main__":
    sys.exit(_main())
