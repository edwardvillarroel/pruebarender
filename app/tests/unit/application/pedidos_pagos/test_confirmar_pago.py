from __future__ import annotations

import uuid

import pytest

from app.application.common.referencias import codificar_referencia
from app.application.pedidos_pagos.procesar_pago import ProcesarPago
from app.domain.entities.detalle_pedido import DetallePedido
from app.domain.entities.pago import Pago
from app.domain.entities.pedido import Pedido
from app.domain.enums import EstadoPago, EstadoPedido
from app.domain.interfaces.pasarela_pago import ErrorPasarela


class _Pedidos:
    def __init__(self, pedido):
        self.pedido = pedido
        self.estados: list[EstadoPedido] = []

    def get_by_id(self, pedido_id):
        return self.pedido if pedido_id == self.pedido.id else None

    def actualizar_estado(self, pedido_id, estado):
        self.estados.append(estado)
        self.pedido.estado = estado


class _Pagos:
    def __init__(self, pago):
        self.pago = pago
        self.actualizados: list[EstadoPago] = []

    def get_by_pedido(self, pedido_id):
        return self.pago

    def update(self, pago):
        self.actualizados.append(pago.estado)


class _Productos:
    def __init__(self, hay_stock: bool = True):
        self.hay_stock = hay_stock
        self.descontados: list[list] = []

    def descontar_stock(self, items):
        if not self.hay_stock:
            return False
        self.descontados.append(list(items))
        return True

    def listar_avisos_stock_pendientes(self, ids):
        return []

    def marcar_aviso_stock_notificado(self, ids):
        return None


class _Carritos:
    def __init__(self):
        self.eliminados: list[str] = []

    def eliminar(self, usuario_id):
        self.eliminados.append(usuario_id)


class _Correo:
    def __init__(self):
        self.enviados: list[tuple] = []
        self.admin_pedidos: list[tuple] = []

    def enviar_comprobante_pedido(self, pedido, email, estado_pago):
        self.enviados.append((pedido.id, email, estado_pago))

    def avisar_admin_pedido_pagado(self, pedido, email, estado_pago):
        self.admin_pedidos.append((pedido.id, email, estado_pago))

    def avisar_admin_stock_bajo(self, productos):
        return None

    def avisar_admin_nueva_cotizacion(self, solicitud):  # pragma: no cover
        raise AssertionError("no se usa en estos tests")

    def enviar_estado_cotizacion(self, *args, **kwargs):  # pragma: no cover
        raise AssertionError("no se usa en estos tests")


class _Pasarela:
    def __init__(self, notificacion_valida: bool = True):
        self.notificacion_valida = notificacion_valida

    def crear_intento(self, solicitud):  # pragma: no cover
        raise AssertionError("no se usa en estos tests")

    def verificar_firma(self, parametros):
        return True

    def validar_notificacion(self, parametros):
        return self.notificacion_valida


def _escenario(*, total: int = 1000, hay_stock: bool = True, notificacion_valida: bool = True):
    pedido = Pedido(
        usuario_id=uuid.uuid4(),
        total=total,
        direccion_envio='{"email": "ana@caracterizacion.test"}',
    )
    pedido.detalles = [
        DetallePedido(
            pedido_id=pedido.id,
            producto_id=uuid.uuid4(),
            cantidad=1,
            precio_unitario=total,
            nombre="Producto",
        )
    ]
    pago = Pago(pedido_id=pedido.id, monto=total, proveedor="tuu")
    pedidos = _Pedidos(pedido)
    pagos = _Pagos(pago)
    productos = _Productos(hay_stock)
    carritos = _Carritos()
    correo = _Correo()
    servicio = ProcesarPago(
        pedidos=pedidos,
        pagos=pagos,
        productos=productos,
        pasarela=_Pasarela(notificacion_valida),
        carritos=carritos,
        correo=correo,
    )
    return servicio, pedido, pago, pedidos, pagos, productos, carritos, correo


def _parametros(pedido, monto: int | str | None = 1000, resultado: str = "completed"):
    datos = {
        "x_reference": codificar_referencia(pedido.id),
        "x_result": resultado,
    }
    if monto is not None:
        datos["x_amount"] = str(monto)
    return datos


def test_un_pago_completado_descuenta_stock_y_confirma():
    servicio, pedido, pago, _, _, productos, carritos, correo = _escenario()

    resultado = servicio.confirmar(_parametros(pedido))

    assert resultado.estado == "completado"
    assert pago.estado == EstadoPago.COMPLETADO
    assert pedido.estado == EstadoPedido.PENDIENTE
    assert len(productos.descontados) == 1
    assert carritos.eliminados == [str(pedido.usuario_id)]
    assert correo.enviados and correo.enviados[0][2] == "completado"


def test_el_monto_notificado_tiene_que_coincidir_con_el_pago():
    servicio, pedido, pago, pedidos, _, _, carritos, _ = _escenario()

    with pytest.raises(ErrorPasarela, match="monto"):
        servicio.confirmar(_parametros(pedido, monto=999))

    assert pago.estado == EstadoPago.PENDIENTE
    assert pedidos.estados == []
    assert carritos.eliminados == []


def test_sin_monto_en_la_notificacion_se_rechaza():
    servicio, pedido, pago, _, _, _, _, _ = _escenario()

    with pytest.raises(ErrorPasarela, match="monto"):
        servicio.confirmar(_parametros(pedido, monto=None))

    assert pago.estado == EstadoPago.PENDIENTE


def test_un_pago_completado_sin_registro_de_pago_se_rechaza():
    servicio, pedido, _, pedidos, pagos, _, carritos, _ = _escenario()
    pagos.pago = None

    with pytest.raises(ErrorPasarela, match="pago registrado"):
        servicio.confirmar(_parametros(pedido))

    assert pedidos.estados == []
    assert carritos.eliminados == []


def test_una_notificacion_de_otra_cuenta_o_moneda_se_rechaza():
    servicio, pedido, pago, _, _, _, _, _ = _escenario(notificacion_valida=False)

    with pytest.raises(ErrorPasarela, match="cuenta o moneda"):
        servicio.confirmar(_parametros(pedido))

    assert pago.estado == EstadoPago.PENDIENTE


def test_si_el_stock_se_agota_el_pago_queda_completado_y_el_pedido_pendiente():
    servicio, pedido, pago, pedidos, _, _, carritos, correo = _escenario(
        hay_stock=False
    )

    resultado = servicio.confirmar(_parametros(pedido))

    assert resultado.estado == "completado_sin_stock"
    assert pago.estado == EstadoPago.COMPLETADO
    assert pedido.estado == EstadoPedido.PENDIENTE
    assert pedidos.estados == [], "no se puede cancelar un pedido ya cobrado"
    assert carritos.eliminados == [str(pedido.usuario_id)]
    assert correo.enviados == [], "no se manda comprobante de una venta sin stock"
    _, _, estado_aviso = correo.admin_pedidos[0]
    assert estado_aviso == "pagado_sin_stock"
