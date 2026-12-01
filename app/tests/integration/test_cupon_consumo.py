from __future__ import annotations

import threading

from app.domain.entities.cupon import Cupon
from app.infrastructure.database.connection import db
from app.infrastructure.database.models.cupon_model import CuponModel
from app.infrastructure.repositories.cupon_repository import CuponRepository


def _crear(codigo: str, **kwargs) -> object:
    modelo = CuponModel(codigo=codigo, tipo="porcentaje", valor=10, **kwargs)
    db.session.add(modelo)
    db.session.commit()
    return modelo.id


def _borrar(cupon_id) -> None:
    db.session.execute(
        db.text("DELETE FROM cupones WHERE id = :i"), {"i": cupon_id}
    )
    db.session.commit()


def test_consumir_gana_una_sola_vez_entre_hilos(app, usuario, centinela):
    usuario_id = usuario.id
    with app.app_context():
        cupon_id = _crear(f"{centinela}-unico", activo=True, uso_unico=True)
        db.session.remove()

    barrera = threading.Barrier(2)
    resultados: list[bool] = []
    candado = threading.Lock()

    def _intentar():
        with app.app_context():
            barrera.wait(timeout=15)
            cupon = Cupon(id=cupon_id, codigo="unico", uso_unico=True)
            ok = CuponRepository().consumir(cupon, usuario_id)
            with candado:
                resultados.append(ok)

    hilos = [threading.Thread(target=_intentar) for _ in range(2)]
    try:
        for hilo in hilos:
            hilo.start()
        for hilo in hilos:
            hilo.join(timeout=30)

        assert len(resultados) == 2, f"un hilo no terminó: {resultados}"
        assert resultados.count(True) == 1, (
            f"exactamente un pago debía ganar el cupón, pero los resultados "
            f"fueron {resultados}: el consumo no es atómico"
        )

        with app.app_context():
            fila = db.session.execute(
                db.text("SELECT usado_en, usado_por FROM cupones WHERE id = :i"),
                {"i": cupon_id},
            ).one()
            assert fila[0] is not None
            assert str(fila[1]) == str(usuario_id)
    finally:
        with app.app_context():
            _borrar(cupon_id)
            db.session.remove()


def test_consumir_no_toma_un_cupon_inactivo(app, usuario, centinela):
    usuario_id = usuario.id
    with app.app_context():
        cupon_id = _crear(f"{centinela}-inactivo", activo=False, uso_unico=True)
        try:
            cupon = Cupon(id=cupon_id, codigo="inactivo", uso_unico=True)
            assert CuponRepository().consumir(cupon, usuario_id) is False
        finally:
            _borrar(cupon_id)
            db.session.remove()


def test_liberar_no_reactiva_un_cupon_deshabilitado(app, usuario, centinela):
    usuario_id = usuario.id
    with app.app_context():
        cupon_id = _crear(f"{centinela}-liberar", activo=True, uso_unico=True)
        repo = CuponRepository()
        try:
            assert repo.consumir(repo.get_by_id(cupon_id), usuario_id) is True

            modelo = db.session.get(CuponModel, cupon_id)
            modelo.activo = False
            db.session.commit()

            liberado = repo.liberar(repo.get_by_id(cupon_id), usuario_id)

            assert liberado.usado is False
            assert liberado.activo is False
        finally:
            _borrar(cupon_id)
            db.session.remove()
