

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class SolicitudPago:


    monto: int
    referencia: str
    descripcion: str
    nombre_cliente: str
    email_cliente: str
    telefono_cliente: str
    apellido_cliente: str = ""


@dataclass
class ResultadoIntentoPago:


    url: str
    token: str


class ErrorPasarela(Exception):
    """La pasarela no pudo abrir/confirmar el intento de pago."""


class PasarelaPago(ABC):

    @abstractmethod
    def crear_intento(self, solicitud: SolicitudPago) -> ResultadoIntentoPago:
        raise NotImplementedError

    @abstractmethod
    def verificar_firma(self, parametros: dict[str, str]) -> bool:
        raise NotImplementedError

    def validar_notificacion(self, parametros: dict[str, str]) -> bool:
        """Chequeos de la notificación que van más allá de la firma.

        La firma prueba que el mensaje lo emitió la pasarela con nuestro
        secreto; esto agrega la semántica propia del proveedor (cuenta y
        moneda). Por defecto no exige nada, así que las implementaciones que
        no lo necesiten no cambian.
        """
        return True
