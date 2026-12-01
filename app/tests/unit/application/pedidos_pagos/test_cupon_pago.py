from __future__ import annotations

import uuid

import pytest

from app.application.common.dto import IniciarPagoDTO, ItemPedidoDTO
from app.application.pedidos_pagos.procesar_pago import ProcesarPago
from app.domain.entities.cupon import Cupon
from app.domain.entities.producto import Producto
from app.domain.interfaces.pasarela_pago import ResultadoIntentoPago

CATEGORIA_ID = uuid.uuid4()


class _Productos:
    def __init__(self, producto):
        self._producto = producto

    def get_by_id(self, producto_id):
        return self._producto if producto_id == self._producto.id else None


class _Pedidos:
    def __init__(self):
        self.creados = []
        self.borrados = []

    def crear_con_detalles(self, pedido, detalles):
        self.creados.append((pedido, detalles))

    def delete(self, pedido):
        self.borrados.append(pedido)


class _Pagos:
    def __init__(self):
        self.agregados = []

    def get_by_clave_idempotencia(self, clave):
        return None

    def add(self, pago):
        self.agregados.append(pago)

    def update(self, pago):
        pass


class _Pasarela:
    def __init__(self):
        self.llamadas = 0

    def crear_intento(self, solicitud):
        self.llamadas += 1
        return ResultadoIntentoPago(url="https://pago.test", token="token")

    def verificar_firma(self, parametros):
        return True


class _Cupones:
    def __init__(self, gana: bool):
        self.gana = gana
        self.consumos = 0

    def get_by_codigo(self, codigo):
        return Cupon(
            codigo="APOLO10", tipo="porcentaje", valor=10, uso_unico=True
        )

    def consumir(self, cupon, usuario_id):
        self.consumos += 1
        return self.gana


def _servicio(gana: bool):
    producto = Producto(
        nombre="Producto", categoria_id=CATEGORIA_ID, precio=1000, stock=10
    )
    pedidos = _Pedidos()
    pagos = _Pagos()
    pasarela = _Pasarela()
    cupones = _Cupones(gana)
    servicio = ProcesarPago(
        pedidos=pedidos,
        pagos=pagos,
        productos=_Productos(producto),
        pasarela=pasarela,
        carritos=None,
        cupones=cupones,
    )
    dto = IniciarPagoDTO(
        usuario_id=uuid.uuid4(),
        items=[ItemPedidoDTO(producto_id=producto.id, cantidad=1)],
        entrega="retiro",
        cupon_codigo="APOLO10",
    )
    return servicio, dto, pedidos, pagos, pasarela, cupones


def test_el_cupon_se_consume_al_iniciar_el_pago():
    servicio, dto, pedidos, pagos, pasarela, cupones = _servicio(gana=True)

    servicio.iniciar(dto)

    assert cupones.consumos == 1
    assert len(pedidos.creados) == 1
    pedido, _ = pedidos.creados[0]
    assert pedido.descuento_cupon == 100
    assert pedido.total == 900
    assert len(pagos.agregados) == 1
    assert pasarela.llamadas == 1


def test_si_otro_pago_consumio_el_cupon_el_segundo_no_abre_pago():
    servicio, dto, pedidos, pagos, pasarela, cupones = _servicio(gana=False)

    with pytest.raises(ValueError, match="Cupón inválido o ya utilizado"):
        servicio.iniciar(dto)

    assert cupones.consumos == 1
    assert len(pedidos.borrados) == 1
    assert pagos.agregados == []
    assert pasarela.llamadas == 0
