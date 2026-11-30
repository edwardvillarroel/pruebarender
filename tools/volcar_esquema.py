"""Vuelca el esquema real de PostgreSQL a Markdown, sin inventar nada.

A diferencia de un dump de columnas, este script lee `pg_constraint`,
`pg_indexes`, `pg_class` y `pg_policies`, asi que muestra las PK, UNIQUE, FK,
CHECK y RLS que existen de verdad en la base.

Uso (con el venv del proyecto):

    python tools/volcar_esquema.py
    python tools/volcar_esquema.py --salida docs/esquema_real.md

La conexion sale de DATABASE_URL. El script es de solo lectura.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
ESQUEMA = "public"


def _cargar_env() -> None:
    ruta = RAIZ / ".env"
    if not ruta.exists():
        return
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        clave, _, valor = linea.partition("=")
        os.environ.setdefault(clave.strip(), valor.strip().strip("'\""))


def _tablas(cur) -> list[str]:
    cur.execute(
        """
        SELECT c.relname
        FROM pg_class c
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = %s AND c.relkind = 'r'
        ORDER BY c.relname
        """,
        (ESQUEMA,),
    )
    return [fila[0] for fila in cur.fetchall()]


def _columnas(cur) -> dict[str, list[tuple]]:
    cur.execute(
        """
        SELECT table_name, column_name, data_type, udt_name,
               numeric_precision, numeric_scale, character_maximum_length,
               is_nullable, column_default
        FROM information_schema.columns
        WHERE table_schema = %s
        ORDER BY table_name, ordinal_position
        """,
        (ESQUEMA,),
    )
    columnas: dict[str, list[tuple]] = {}
    for fila in cur.fetchall():
        columnas.setdefault(fila[0], []).append(fila[1:])
    return columnas


def _constraints(cur) -> dict[str, list[tuple]]:
    cur.execute(
        """
        SELECT conrelid::regclass::text AS tabla,
               CASE contype
                    WHEN 'p' THEN 'PRIMARY KEY'
                    WHEN 'u' THEN 'UNIQUE'
                    WHEN 'f' THEN 'FOREIGN KEY'
                    WHEN 'c' THEN 'CHECK'
                    ELSE contype::text
               END AS tipo,
               conname,
               pg_get_constraintdef(oid)
        FROM pg_constraint
        WHERE connamespace = %s::regnamespace
        ORDER BY 1, 2, 3
        """,
        (ESQUEMA,),
    )
    salida: dict[str, list[tuple]] = {}
    for tabla, tipo, nombre, definicion in cur.fetchall():
        salida.setdefault(tabla, []).append((tipo, nombre, definicion))
    return salida


def _indices(cur) -> dict[str, list[tuple]]:
    cur.execute(
        """
        SELECT tablename, indexname, indexdef
        FROM pg_indexes
        WHERE schemaname = %s
        ORDER BY tablename, indexname
        """,
        (ESQUEMA,),
    )
    salida: dict[str, list[tuple]] = {}
    for tabla, nombre, definicion in cur.fetchall():
        salida.setdefault(tabla, []).append((nombre, definicion))
    return salida


def _rls(cur) -> dict[str, bool]:
    cur.execute(
        """
        SELECT c.relname, c.relrowsecurity
        FROM pg_class c
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = %s AND c.relkind = 'r'
        """,
        (ESQUEMA,),
    )
    return {fila[0]: fila[1] for fila in cur.fetchall()}


def _policies(cur) -> dict[str, list[tuple]]:
    cur.execute(
        """
        SELECT tablename, policyname, cmd,
               array_to_string(roles, ', '), qual, with_check
        FROM pg_policies
        WHERE schemaname = %s
        ORDER BY tablename, policyname
        """,
        (ESQUEMA,),
    )
    salida: dict[str, list[tuple]] = {}
    for fila in cur.fetchall():
        salida.setdefault(fila[0], []).append(fila[1:])
    return salida


def _tipo(fila: tuple) -> str:
    _, _, udt, precision, escala, largo, _, _ = fila
    if udt == "numeric":
        if precision is not None:
            return f"{udt}({precision},{escala})"
        return udt
    if udt in ("int8", "int4", "int2"):
        return udt
    if largo is not None:
        return f"{udt}({largo})"
    return udt


def _fila_md(celdas: list[str]) -> str:
    return "| " + " | ".join(c.replace("|", "\\|") for c in celdas) + " |"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--salida",
        type=Path,
        help="Archivo Markdown de destino (por defecto, stdout)",
    )
    parser.add_argument("--url", help="DSN a usar en vez de DATABASE_URL")
    args = parser.parse_args()

    _cargar_env()
    url = args.url or os.environ.get("DATABASE_URL")
    if not url:
        parser.error("Falta DATABASE_URL (o --url).")

    import psycopg2

    conexion = psycopg2.connect(url)
    try:
        cur = conexion.cursor()
        cur.execute("SELECT current_database(), version()")
        base, version = cur.fetchone()

        tablas = _tablas(cur)
        columnas = _columnas(cur)
        constraints = _constraints(cur)
        indices = _indices(cur)
        rls = _rls(cur)
        policies = _policies(cur)

        lineas: list[str] = [
            "# Esquema real de PostgreSQL",
            "",
            "Generado por `tools/volcar_esquema.py`. No editar a mano:",
            "se regenera contra la base y refleja lo que existe de verdad.",
            "",
            f"- Base: `{base}`",
            f"- Servidor: `{version.splitlines()[0]}`",
            f"- Esquema: `{ESQUEMA}`",
            f"- Tablas: {len(tablas)}",
            f"- Tablas con RLS: {sum(1 for v in rls.values() if v)}",
            "",
        ]

        resumen_fk = []
        resumen_unique = []

        for tabla in tablas:
            lineas += [f"## {tabla}", ""]
            lineas.append("### Columnas")
            lineas.append("")
            lineas.append(_fila_md(["Columna", "Tipo", "NULL", "Default"]))
            lineas.append(_fila_md(["---"] * 4))
            for fila in columnas.get(tabla, []):
                nombre, _data_type, _udt, _p, _e, _l, nullable, default = fila
                lineas.append(
                    _fila_md(
                        [
                            nombre,
                            _tipo(fila),
                            "si" if nullable == "YES" else "NO",
                            (default or "").replace("\n", " "),
                        ]
                    )
                )
            lineas.append("")

            propios = constraints.get(tabla, [])
            lineas.append("### Constraints")
            lineas.append("")
            if propios:
                lineas.append(_fila_md(["Tipo", "Nombre", "Definicion"]))
                lineas.append(_fila_md(["---"] * 3))
                for tipo, nombre, definicion in propios:
                    lineas.append(_fila_md([tipo, nombre, definicion]))
                    if tipo == "FOREIGN KEY":
                        resumen_fk.append((tabla, nombre, definicion))
                    if tipo == "UNIQUE":
                        resumen_unique.append((tabla, nombre, definicion))
            else:
                lineas.append("_Sin constraints._")
            lineas.append("")

            propios_idx = indices.get(tabla, [])
            lineas.append("### Indices")
            lineas.append("")
            if propios_idx:
                lineas.append(_fila_md(["Nombre", "Definicion"]))
                lineas.append(_fila_md(["---"] * 2))
                for nombre, definicion in propios_idx:
                    lineas.append(_fila_md([nombre, definicion]))
            else:
                lineas.append("_Sin indices._")
            lineas.append("")

            lineas.append(f"### RLS: {'habilitado' if rls.get(tabla) else 'DESHABILITADO'}")
            lineas.append("")
            propias_pol = policies.get(tabla, [])
            if propias_pol:
                lineas.append(_fila_md(["Policy", "Comando", "Roles", "USING", "WITH CHECK"]))
                lineas.append(_fila_md(["---"] * 5))
                for nombre, comando, roles, qual, with_check in propias_pol:
                    lineas.append(
                        _fila_md(
                            [
                                nombre,
                                comando,
                                roles or "",
                                (qual or "").replace("\n", " "),
                                (with_check or "").replace("\n", " "),
                            ]
                        )
                    )
            else:
                lineas.append("_Sin policies (deny total salvo superusuario)._")
            lineas.append("")

        lineas += ["## Resumen de FKs", ""]
        lineas.append(_fila_md(["Tabla", "Nombre", "Definicion"]))
        lineas.append(_fila_md(["---"] * 3))
        for tabla, nombre, definicion in resumen_fk:
            lineas.append(_fila_md([tabla, nombre, definicion]))
        lineas += ["", f"Total FKs: {len(resumen_fk)}", ""]

        lineas += ["## Resumen de UNIQUE", ""]
        lineas.append(_fila_md(["Tabla", "Nombre", "Definicion"]))
        lineas.append(_fila_md(["---"] * 3))
        for tabla, nombre, definicion in resumen_unique:
            lineas.append(_fila_md([tabla, nombre, definicion]))
        lineas += ["", f"Total UNIQUE: {len(resumen_unique)}", ""]

        texto = "\n".join(lineas) + "\n"
        if args.salida:
            args.salida.parent.mkdir(parents=True, exist_ok=True)
            args.salida.write_text(texto, encoding="utf-8")
            print(f"Escrito {args.salida} ({len(tablas)} tablas, {len(resumen_fk)} FKs)")
        else:
            print(texto)
    finally:
        conexion.close()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
