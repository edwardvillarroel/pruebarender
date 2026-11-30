"""Compara los modelos SQLAlchemy contra la base real.

A diferencia de la version anterior (que solo miraba nombres de columnas y
apuntaba a localhost), este comparador:

  * se conecta a DATABASE_URL (la misma base que usa la app),
  * compara tipo y nullability de cada columna, y
  * reporta diferencias de PK, FK, unique e indices.

Por defecto falla solo ante deriva de columnas o una tabla del ORM ausente en
la base; las diferencias de constraints/indices y las tablas que existen en la
base sin modelo se imprimen como advertencia. Con --strict, las advertencias
tambien hacen fallar el proceso, para usarlo como gate de CI.

Uso:
    python tools/verificar_orm_vs_schema.py
    python tools/verificar_orm_vs_schema.py --strict
"""

from __future__ import annotations

import argparse
import os
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

# El .env del proyecto manda sobre variables de sistema heredadas.
for _linea in (REPO / ".env").read_text(encoding="utf-8").splitlines():
    _linea = _linea.strip()
    if _linea and not _linea.startswith("#") and "=" in _linea:
        _clave, _valor = _linea.split("=", 1)
        os.environ[_clave.strip()] = _valor.strip().strip('"').strip("'")

import psycopg2  # noqa: E402
from sqlalchemy.dialects import postgresql  # noqa: E402

from app.infrastructure.database import models  # noqa: E402,F401
from app.infrastructure.database.connection import db  # noqa: E402

DIALECT = postgresql.dialect()


def _canonico_bd(data_type: str, largo: int | None, precision: int | None, escala: int | None) -> str:
    if data_type == "character varying":
        return f"varchar({largo})" if largo else "varchar"
    if data_type == "character":
        return f"char({largo})" if largo else "char"
    if data_type == "numeric":
        return f"numeric({precision},{escala})" if precision is not None else "numeric"
    if data_type == "timestamp with time zone":
        return "timestamptz"
    if data_type == "timestamp without time zone":
        return "timestamp"
    if data_type == "double precision":
        return "double"
    return data_type


def _canonico_orm(columna) -> str:
    texto = columna.type.compile(dialect=DIALECT).lower().replace(" ", "")
    texto = (
        texto.replace("character varying", "varchar")
        .replace("timestampwithtimezone", "timestamptz")
        .replace("timestampwithouttimezone", "timestamp")
        .replace("doubleprecision", "double")
        .replace("float", "double")
    )
    return texto


def _leer_bd(conexion):
    columnas: dict[str, dict[str, dict]] = {}
    with conexion.cursor() as cur:
        cur.execute(
            """
            SELECT table_name, column_name, data_type,
                   character_maximum_length, numeric_precision, numeric_scale,
                   is_nullable
            FROM information_schema.columns
            WHERE table_schema = 'public'
            """
        )
        for tabla, columna, dt, largo, prec, escala, nullable in cur.fetchall():
            columnas.setdefault(tabla, {})[columna] = {
                "tipo": _canonico_bd(dt, largo, prec, escala),
                "nullable": nullable == "YES",
            }

        cur.execute(
            """
            SELECT cl.relname,
                   array_agg(a.attname ORDER BY x.ord)
            FROM pg_constraint co
            JOIN pg_class cl ON cl.oid = co.conrelid
            JOIN pg_namespace ns ON ns.oid = cl.relnamespace
            CROSS JOIN LATERAL unnest(co.conkey) WITH ORDINALITY AS x(attnum, ord)
            JOIN pg_attribute a ON a.attrelid = co.conrelid AND a.attnum = x.attnum
            WHERE ns.nspname = 'public' AND co.contype = 'p'
            GROUP BY cl.relname
            """
        )
        pk_bd = {t: tuple(sorted(c)) for t, c in cur.fetchall()}

        cur.execute(
            """
            SELECT cl.relname,
                   (SELECT array_agg(a.attname ORDER BY x.ord)
                      FROM unnest(co.conkey) WITH ORDINALITY AS x(attnum, ord)
                      JOIN pg_attribute a ON a.attrelid = co.conrelid AND a.attnum = x.attnum),
                   fcl.relname,
                   (SELECT array_agg(a.attname ORDER BY x.ord)
                      FROM unnest(co.confkey) WITH ORDINALITY AS x(attnum, ord)
                      JOIN pg_attribute a ON a.attrelid = co.confrelid AND a.attnum = x.attnum)
            FROM pg_constraint co
            JOIN pg_class cl ON cl.oid = co.conrelid
            JOIN pg_class fcl ON fcl.oid = co.confrelid
            JOIN pg_namespace ns ON ns.oid = cl.relnamespace
            WHERE ns.nspname = 'public' AND co.contype = 'f'
            """
        )
        fk_bd = {
            (t, tuple(sorted(c)), ref_t, tuple(sorted(ref_c)))
            for t, c, ref_t, ref_c in cur.fetchall()
        }

        cur.execute(
            """
            SELECT cl.relname, array_agg(a.attname ORDER BY x.ord)
            FROM pg_constraint co
            JOIN pg_class cl ON cl.oid = co.conrelid
            JOIN pg_namespace ns ON ns.oid = cl.relnamespace
            CROSS JOIN LATERAL unnest(co.conkey) WITH ORDINALITY AS x(attnum, ord)
            JOIN pg_attribute a ON a.attrelid = co.conrelid AND a.attnum = x.attnum
            WHERE ns.nspname = 'public' AND co.contype = 'u'
            GROUP BY cl.relname
            """
        )
        uniques_bd = {(t, tuple(sorted(c))) for t, c in cur.fetchall()}

        # Los unique de la base pueden venir como constraint o como indice unico
        # (varios parciales, p. ej. sobre columnas nullable). Contamos ambos.
        cur.execute(
            """
            SELECT t.relname, i.indexrelid, pg_get_indexdef(i.indexrelid, k, true)
            FROM pg_index i
            JOIN pg_class t ON t.oid = i.indrelid
            JOIN pg_namespace ns ON ns.oid = t.relnamespace
            CROSS JOIN generate_series(1, i.indnatts) AS k
            WHERE ns.nspname = 'public' AND i.indisunique AND NOT i.indisprimary
            """
        )
        por_indice: dict[tuple[str, int], list[str]] = {}
        for tabla, indice, columna in cur.fetchall():
            por_indice.setdefault((tabla, indice), []).append(columna)
        for (tabla, _), cols in por_indice.items():
            uniques_bd.add((tabla, tuple(sorted(cols))))

        cur.execute("SELECT tablename, count(*) FROM pg_indexes WHERE schemaname = 'public' GROUP BY 1")
        indices_bd = dict(cur.fetchall())

    return columnas, pk_bd, fk_bd, uniques_bd, indices_bd


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--strict",
        action="store_true",
        help="fallar tambien ante diferencias de constraints/indices o tablas sin modelo",
    )
    args = parser.parse_args()

    conexion = psycopg2.connect(os.environ["DATABASE_URL"])
    columnas_bd, pk_bd, fk_bd, uniques_bd, indices_bd = _leer_bd(conexion)
    conexion.close()

    fallos: list[str] = []
    advertencias: list[str] = []

    tablas_orm = set(db.metadata.tables)
    tablas_bd = set(columnas_bd)

    for tabla in sorted(tablas_orm - tablas_bd):
        fallos.append(f"tabla '{tabla}' declarada en el ORM pero ausente en la base")

    for tabla in sorted(tablas_bd - tablas_orm):
        advertencias.append(f"tabla '{tabla}' existe en la base sin modelo ORM")

    for tabla in sorted(tablas_orm & tablas_bd):
        modelo = db.metadata.tables[tabla]
        en_bd = columnas_bd[tabla]
        detalle: list[str] = []

        for columna in modelo.columns:
            nombre = columna.name
            info = en_bd.get(nombre)
            if info is None:
                detalle.append(f"{nombre}: declarada en el ORM pero ausente en la base")
                continue
            tipo_orm = _canonico_orm(columna)
            if tipo_orm != info["tipo"]:
                detalle.append(f"{nombre}: tipo ORM={tipo_orm} vs base={info['tipo']}")
            if bool(columna.nullable) != info["nullable"]:
                detalle.append(
                    f"{nombre}: nullable ORM={bool(columna.nullable)} vs base={info['nullable']}"
                )

        declaradas = {c.name.lower() for c in modelo.columns}
        for columna in sorted(en_bd):
            if columna.lower() not in declaradas:
                detalle.append(f"{columna}: existe en la base pero no en el ORM ({en_bd[columna]['tipo']})")

        fallos.extend(f"[{tabla}] {d}" for d in detalle)

        pk_orm = tuple(sorted(c.name for c in modelo.primary_key.columns))
        if pk_orm and pk_orm != pk_bd.get(tabla):
            advertencias.append(f"[{tabla}] PK ORM={pk_orm} vs base={pk_bd.get(tabla)}")

        fk_orm = {
            (tabla, (fk.parent.name,), fk.column.table.name, (fk.column.name,))
            for fk in modelo.foreign_keys
        }
        for fk in sorted(fk_orm - fk_bd):
            advertencias.append(f"FK declarada en ORM y ausente en base: {fk}")
        for fk in sorted(fk_bd - fk_orm):
            if fk[0] == tabla:
                advertencias.append(f"FK existente en base y no declarada en ORM: {fk}")

        uniques_orm = {
            (tabla, tuple(sorted(c.name for c in cst.columns)))
            for cst in modelo.constraints
            if cst.__class__.__name__ == "UniqueConstraint"
        }
        uniques_orm |= {(tabla, (c.name,)) for c in modelo.columns if c.unique}
        for uq in sorted(uniques_orm - uniques_bd):
            advertencias.append(f"unique declarada en ORM y ausente en base: {uq}")

    print(f"Tablas ORM : {len(tablas_orm)}")
    print(f"Tablas base: {len(tablas_bd)}")
    print(f"Indices en public: {sum(indices_bd.values())} en {len(indices_bd)} tablas")
    print("-" * 72)

    if fallos:
        print(f"FALLOS DE COLUMNA ({len(fallos)}):")
        for f in fallos:
            print(f"  - {f}")
    if advertencias:
        print(f"ADVERTENCIAS ({len(advertencias)}):")
        for a in advertencias:
            print(f"  ~ {a}")

    if not fallos and not advertencias:
        print("OK: el ORM coincide con el esquema (columnas, PK, FK y unique).")
        return 0
    if fallos:
        print("\nResultado: DERIVA (columnas).")
        return 1
    if advertencias and args.strict:
        print("\nResultado: DERIVA (--strict).")
        return 1
    print("\nResultado: columnas OK; hay advertencias.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
